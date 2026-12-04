import ast
from pathlib import Path

def nodes(text, class_name):
    cls = next(n for n in ast.parse(text).body if isinstance(n, ast.ClassDef) and n.name == class_name)
    return cls, {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}

def start(node):
    return min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1

def transplant(target_path, source_path, class_name, required, replace=(), baseline_path=None):
    p=Path(target_path);text=p.read_text();cls,current=nodes(text,class_name)
    source=Path(source_path).read_text();_,original=nodes(source,class_name);lines=text.splitlines(keepends=True);src=source.splitlines(keepends=True)
    if baseline_path:
        _,baseline=nodes(Path(baseline_path).read_text(),class_name)
        for name in replace:
            assert ast.dump(current[name]) == ast.dump(baseline[name]), 'Concurrent method change: '+name
    for name in sorted(replace,key=lambda n:start(current[n]),reverse=True):
        node=current[name];s=original[name];lines[start(node):node.end_lineno]=src[start(s):s.end_lineno]
    text=''.join(lines);cls,current=nodes(text,class_name);lines=text.splitlines(keepends=True)
    extra='\n'+''.join(''.join(src[start(original[n]):original[n].end_lineno])+'\n\n' for n in sorted(required-set(current)))
    lines.insert(cls.end_lineno,extra);text=''.join(lines);ast.parse(text);p.write_text(text)

transplant('/app/ui/www/apiclient/regionapi.py','/tmp/cleanup-regionapi-source.py','RegionInvokeApi',
           {'prepare_cleanup_installation','verify_cleanup_system_identity','prepare_cleanup_registry_view'},
           replace=('_cleanup_control_request',))
transplant('/app/ui/console/services/rbd_plugin_sync_service.py','/tmp/cleanup-rbd-sync-source.py','RBDPluginSyncService',
           set(),replace=('reconcile','_reconcile_platform_plugin','_fail'),baseline_path='/tmp/cleanup-rbd-sync-baseline.py')
p=Path('/app/ui/console/services/rbd_plugin_sync_service.py');p.write_text('from console.services.cleanup_installation import requires_cleanup_bootstrap, requires_managed_cleanup, bundled_cleanup_registration\n'+p.read_text())
# Preserve the current installer, replacing only its legacy cleanup condition.
p=Path('/app/ui/console/services/market_app/app_upgrade.py');text=p.read_text();tree=ast.parse(text);cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AppUpgrade');replacements=[];imports=[]
for method in cls.body:
    if not isinstance(method,ast.FunctionDef) or method.name not in ('install','upgrade'):continue
    found=False
    for node in ast.walk(method):
        if isinstance(node,ast.If):
            expr=ast.get_source_segment(text,node.test)
            if 'rainbond-disk' in expr and 'platform_plugin' in expr:
                replacements.append((node.test.lineno-1,node.test.col_offset,node.test.end_lineno-1,node.test.end_col_offset));found=True
    if found:imports.append(method.body[0].lineno-1)
lines=text.splitlines(keepends=True)
for a,b,c,d in sorted(replacements,reverse=True):
    lines[a:c+1]=[lines[a][:b]+'requires_cleanup_bootstrap(self.app_template)'+lines[c][d:]]
text=''.join(lines);cls=next(n for n in ast.parse(text).body if isinstance(n,ast.ClassDef) and n.name=='AppUpgrade');lines=text.splitlines(keepends=True)
for method in sorted([n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in ('install','upgrade')],key=lambda n:n.lineno,reverse=True):
    lines.insert(method.body[0].lineno-1,'        from console.services.cleanup_installation import requires_cleanup_bootstrap\n')
p.write_text(''.join(lines));ast.parse(p.read_text())
settings=Path('/app/ui/goodrain_web/settings.py')
if not settings.exists():settings=Path('/app/ui/goodrain_web/settings/__init__.py')
settings.write_text(settings.read_text()+'''\n_cleanup_context_middleware = 'console.services.cleanup_installation_context.CleanupInstallationContextMiddleware'
if _cleanup_context_middleware not in MIDDLEWARE:
    MIDDLEWARE = list(MIDDLEWARE) + [_cleanup_context_middleware]
''')

transplant('/app/ui/console/views/rbd_plugin.py','/tmp/cleanup-plugin-view-source.py','RainbondPluginBackendView',set(),replace=('initial',),baseline_path='/tmp/cleanup-plugin-view-baseline.py')
