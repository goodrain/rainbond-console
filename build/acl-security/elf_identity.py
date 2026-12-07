"""Bounded ELF64 metadata reads for the two native Debian architectures; no loader."""
import struct


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def identity(data, symbols=False):
    require(len(data) >= 64 and data[:6] == b'\x7fELF\x02\x01', 'Expected little-endian ELF64')
    header = struct.unpack_from('<16sHHIQQQIHHHHHH', data)
    machine, phoff, shoff, phsize, phnum, shsize, shnum = header[2], header[5], header[6], header[9], header[10], header[11], header[12]
    require(phnum < 4096 and shnum < 65536, 'ELF table bound exceeded')

    def chunk(offset, size):
        require(0 <= offset <= len(data) and 0 <= size <= len(data) - offset, 'ELF range outside file')
        return data[offset:offset + size]

    def string(table, offset):
        require(0 <= offset < len(table), 'ELF string offset outside table')
        end = table.find(b'\0', offset)
        require(end >= 0, 'Unterminated ELF string')
        return table[offset:end].decode('ascii', errors='strict')

    loads, dynamic = [], None
    if phnum:
        require(phsize == 56, 'Unexpected ELF program-header size')
    for i in range(phnum):
        row = struct.unpack('<IIQQQQQQ', chunk(phoff + i * phsize, phsize))
        if row[0] == 1:
            loads.append((row[3], row[2], row[5]))
        if row[0] == 2:
            require(dynamic is None, 'Duplicate ELF dynamic table')
            dynamic = chunk(row[2], row[5])
    tags = {}
    if dynamic is not None:
        require(len(dynamic) % 16 == 0, 'Malformed ELF dynamic table')
        ended = False
        for i in range(0, len(dynamic), 16):
            tag, value = struct.unpack_from('<qQ', dynamic, i)
            if tag == 0:
                ended = True
                break
            tags.setdefault(tag, []).append(value)
        require(ended, 'ELF dynamic terminator missing')

    def one(tag):
        require(len(tags.get(tag, [])) == 1, 'Missing or duplicate ELF dynamic property')
        return tags[tag][0]

    needed, soname = [], None
    if 1 in tags or 14 in tags:
        address, size = one(5), one(10)
        matches = [offset + address - start for start, offset, length in loads if start <= address and size <= length - (address - start)]
        require(len(matches) == 1, 'ELF dynamic strings not mapped uniquely')
        strings = chunk(matches[0], size)
        needed = [string(strings, value) for value in tags.get(1, [])]
        if 14 in tags:
            soname = string(strings, one(14))
    result = {'machine': machine, 'needed': sorted(needed), 'soname': soname,
              'search_path': bool(15 in tags or 29 in tags), 'defined': {}, 'undefined': {}, 'default_exports': {}}
    if not symbols:
        return result
    if shnum:
        require(shsize == 64, 'Unexpected ELF section-header size')
    sections = [struct.unpack('<IIQQQQIIQQ', chunk(shoff + i * shsize, shsize)) for i in range(shnum)]
    dynsyms = [i for i, row in enumerate(sections) if row[1] == 11]
    if not dynsyms:
        require(not needed, 'Dynamic ACL subject has no inspectable symbol table')
        return result
    require(len(dynsyms) == 1, 'Unexpected ELF dynamic-symbol tables')
    index = dynsyms[0]
    sym = sections[index]
    require(sym[6] < len(sections) and sym[9] == 24 and sym[5] % 24 == 0, 'Malformed dynamic symbols')
    strings_section = sections[sym[6]]
    strings = chunk(strings_section[4], strings_section[5])
    names = {0: '', 1: ''}
    versions = None
    for row in sections:
        if row[1] == 0x6fffffff:
            require(row[6] == index and versions is None, 'Unexpected ELF symbol versions')
            versions = chunk(row[4], row[5])
        if row[1] not in (0x6ffffffd, 0x6ffffffe):
            continue
        body = chunk(row[4], row[5])
        cursor, visited = 0, set()
        while cursor < len(body):
            require(cursor not in visited, 'ELF version chain cycle')
            visited.add(cursor)
            if row[1] == 0x6ffffffd:
                require(cursor + 20 <= len(body), 'Short ELF version definition')
                version, flags, number, count, hashed, aux, following = struct.unpack_from('<HHHHIII', body, cursor)
                require(version == 1 and count > 0 and cursor + aux + 8 <= len(body), 'Invalid ELF version definition')
                name, ignored = struct.unpack_from('<II', body, cursor + aux)
                names[number] = string(strings, name)
            else:
                require(cursor + 16 <= len(body), 'Short ELF version requirement')
                version, count, file_name, aux, following = struct.unpack_from('<HHIII', body, cursor)
                require(version == 1 and count < 4096, 'Invalid ELF version requirement')
                pos, seen_aux = cursor + aux, set()
                for ignored in range(count):
                    require(pos not in seen_aux and pos + 16 <= len(body), 'Invalid ELF version auxiliary chain')
                    seen_aux.add(pos)
                    hashed, flags, number, name, next_aux = struct.unpack_from('<IHHII', body, pos)
                    names[number & 0x7fff] = string(strings, name)
                    if next_aux == 0:
                        require(ignored + 1 == count, 'Short ELF version auxiliary chain')
                    pos += next_aux
            if following == 0:
                break
            require(following > 0 and cursor + following < len(body), 'Invalid ELF version next offset')
            cursor += following
    count = sym[5] // 24
    if versions is not None:
        require(len(versions) == count * 2, 'ELF version/symbol counts differ')
    for i in range(count):
        offset, info, other, defined, value, size = struct.unpack('<IBBHQQ', chunk(sym[4] + i * 24, 24))
        if info >> 4 not in (1, 2) or offset == 0:
            continue
        name = string(strings, offset)
        number = struct.unpack_from('<H', versions, i * 2)[0] if versions is not None else 1
        require(number & 0x7fff in names, 'Unknown ELF version index')
        version = names[number & 0x7fff]
        result['defined' if defined else 'undefined'][name] = version
        if defined and not number & 0x8000:
            result['default_exports'][name] = version
    return result
