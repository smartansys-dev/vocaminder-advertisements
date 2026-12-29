"""Classify PR changes; maintenance authorization is an external review requirement."""
import re, sys, subprocess, ast
from pathlib import Path
from validate_public import validate, read, require, publication_scopes

MAINTENANCE = {'config.json', 'categories.json', 'scripts/reference/districts.json', '.github/CODEOWNERS'}

def classify(paths):
    require(bool(paths), 'Empty change set')
    kinds=set()
    scopes=publication_scopes()
    for p in paths:
        match=re.fullmatch(r'(general|online|india/[a-z0-9-]+/[a-z0-9-]+)/(advertisements\.json|index\.json|categories/[a-z0-9_-]+\.json)',p)
        if match and match.group(1) in scopes:
            kinds.add('publication')
        elif p in MAINTENANCE or re.fullmatch(r'scripts/[a-zA-Z0-9_]+\.py|\.github/workflows/[a-zA-Z0-9_-]+\.ya?ml',p):
            kinds.add('maintenance')
        else: raise ValueError('Unauthorized file: '+p)
    require(len(kinds)==1,'Mixed publication and maintenance changes prohibited')
    return kinds.pop()

def route(base,head,paths):
    kind=classify(paths)
    if kind=='publication':
        validate(base,head,paths)
    else:
        for p in paths:
            f=head/p
            require(f.is_file() and not f.is_symlink(),'Maintenance deletion or unsafe file: '+p)
            if p.endswith('.py'): ast.parse(f.read_text(encoding='utf-8'),filename=p)
            elif p.endswith('.json'): require(type(read(f)) is dict,'Expected JSON object: '+p)
            elif p.endswith(('.yaml','.yml')): require(bool(f.read_text(encoding='utf-8').strip()),'Empty workflow: '+p)
        print('Maintenance static checks passed; independent authorized review required. No candidate code executed.')
    return kind

if __name__=='__main__':
    try:
        base,head=map(Path,sys.argv[1:3])
        paths=subprocess.check_output(['git','diff','--no-renames','--name-only','-z','HEAD',sys.argv[3]],cwd=base).decode().split('\0')[:-1]
        print('PR type:',route(base,head,paths))
    except (ValueError,KeyError,TypeError,OSError,SyntaxError,subprocess.CalledProcessError) as e:
        print('PR safety failed:',e,file=sys.stderr); sys.exit(1)
