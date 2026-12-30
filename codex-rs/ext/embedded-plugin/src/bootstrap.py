import importlib.abc
import importlib.util
import io
import json
import sys

payload = json.load(sys.stdin)
modules = payload["modules"]


class EmbeddedImporter(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name in modules:
            return importlib.util.spec_from_loader(name, self)
        return None

    def exec_module(self, module):
        name = module.__name__
        exec(compile(modules[name], name + ".py", "exec"), module.__dict__)


sys.meta_path.insert(0, EmbeddedImporter())
sys.stdin = io.StringIO(payload["input"])
script = payload["script"]
sys.argv = [script + ".py"]
exec(compile(modules[script], script + ".py", "exec"), {"__name__": "__main__"})
