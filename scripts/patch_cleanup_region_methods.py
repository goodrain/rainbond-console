import ast
from pathlib import Path
names={'prepare_cleanup_installation','verify_cleanup_system_identity','prepare_cleanup_registry_view'}
p=Path('/app/ui/www/apiclient/regionapi.py');text=p.read_text();tree=ast.parse(text);target=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='RegionInvokeApi')
source=Path('/tmp/cleanup-regionapi-source.py').read_text();source_class=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=='RegionInvokeApi')
present={n.name for n in target.body if isinstance(n,ast.FunctionDef)}
methods=[n for n in source_class.body if isinstance(n,ast.FunctionDef) and n.name in names-present]
assert {n.name for n in methods}==names-present
lines=text.splitlines(keepends=True);original=source.splitlines(keepends=True);extra='\n'+''.join(''.join(original[n.lineno-1:n.end_lineno])+'\n\n' for n in methods)
lines.insert(target.end_lineno,extra);updated=''.join(lines);ast.parse(updated);p.write_text(updated)
assert names <= {n.name for n in next(n for n in ast.parse(updated).body if isinstance(n,ast.ClassDef) and n.name=='RegionInvokeApi').body if isinstance(n,ast.FunctionDef)}
