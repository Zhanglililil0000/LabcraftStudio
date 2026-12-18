import unittest
from labcraft import workspace as ws

class Layout(unittest.TestCase):
    def test_grid(self):
        root=ws.grid(2,3,['p'])
        new=ws.divide(root,'p','vertical')
        self.assertEqual(len(ws.check(root)),7)
        ws.swap(root,new,'p')
        ws.remove(root,new,'p')
        self.assertEqual(len(list(ws.rectangles(root,0,0,400,300,5))),6)
        self.assertRaises(ValueError,ws.grid,1,1,ws.keys(root))
        self.assertRaises(ValueError,ws.grid,999,1)
        root['weights'][0]=float('nan')
        self.assertRaises(ValueError,ws.check,root)
        self.assertRaises(ValueError,ws.check,ws.grid(1,2,['a','a']))

if __name__=='__main__': unittest.main()
