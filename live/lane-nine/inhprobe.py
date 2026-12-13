import sys, importlib.util
spec = importlib.util.spec_from_file_location('s', '/var/tmp/lane-nine/autosign-l9.py'); s = importlib.util.module_from_spec(spec); sys.argv=['x']; spec.loader.exec_module(s)
shas = {sys.argv[-1]} if False else None
