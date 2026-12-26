import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import archipelago_private_msvc as tool


class PrivateCompilerTests(unittest.TestCase):
    def test_exact_copy_omits_only_uploader_and_preserves_installed_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'installed';source.mkdir();(root/'build').mkdir()
            for name in ('cl.exe','link.exe','c1xx.dll','c2.dll','vctip.exe','vctip.exe.config','1033/clui.dll'):
                p=source/name;p.parent.mkdir(exist_ok=True);p.write_bytes(name.encode())
            before={p.relative_to(source).as_posix():p.read_bytes() for p in source.rglob('*') if p.is_file()}
            out=root/'build/private'
            with patch.object(tool,'REPO',root):
                tool.prepare(source,out)
                with self.assertRaises(ValueError):tool.prepare(source,out)
            tool.verify(out)
            self.assertFalse((out/'bin/vctip.exe').exists())
            self.assertEqual(before,{p.relative_to(source).as_posix():p.read_bytes() for p in source.rglob('*') if p.is_file()})
            (out/'bin/vctip.exe').write_bytes(b'not allowed')
            with self.assertRaises(ValueError):tool.verify(out)
            (out/'bin/vctip.exe').unlink()
            (out/'bin/cl.exe').write_bytes(b'changed')
            with self.assertRaises(ValueError):tool.verify(out)


if __name__=='__main__':unittest.main()
