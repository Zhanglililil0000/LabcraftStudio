from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from labcraft.catalog import Catalog
from labcraft.assets import create,resolve

class Assets(unittest.TestCase):
    def test_classification(self):
        with TemporaryDirectory() as d:
            root=Path(d).resolve()
            for ext in ('png','md','JPEG','svg','csv'):
                (root/('水.'+ext)).write_bytes(b'1,2\n3,4')
            cat=Catalog(root,{'name':'test'})
            try:
                cat.scan()
                self.assertEqual(len(cat.assets),4)
                self.assertEqual(list(cat.files),['水.csv'])
                self.assertEqual(len(list(root.glob('*.labmeta.json'))),1)
                self.assertRaises(FileExistsError,create,cat,root,'水.md')
                for k in ('../note.md','PlotPlans/a.png','.labcraft/foo.md','C:/notes.md'):
                    self.assertRaises(ValueError,resolve,root,k)
            finally:
                cat.db.close()

if __name__=='__main__': unittest.main()
