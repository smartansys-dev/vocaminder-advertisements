import tempfile, unittest
from pathlib import Path
from route_public_pr import classify, route

class RoutingTest(unittest.TestCase):
    def test_publication(self): self.assertEqual(classify(['general/index.json','india/tamil-nadu/pudukkottai/categories/shopping.json']),'publication')
    def test_maintenance(self): self.assertEqual(classify(['scripts/validate_public.py','.github/workflows/public-safety.yml','categories.json']),'maintenance')
    def test_mixed(self): self.assertRaisesRegex(ValueError,'Mixed',classify,['general/index.json','scripts/validate_public.py'])
    def test_unknown(self): self.assertRaisesRegex(ValueError,'Unauthorized',classify,['general/private.json'])
    def test_empty(self): self.assertRaises(ValueError,classify,[])
    def test_maintenance_static(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); f=root/'scripts/test_example.py'; f.parent.mkdir(); f.write_text('raise RuntimeError("must not execute")')
            self.assertEqual(route(root,root,['scripts/test_example.py']),'maintenance')
            f.write_text('def broken(')
            self.assertRaises(SyntaxError,route,root,root,['scripts/test_example.py'])
            f.unlink(); self.assertRaisesRegex(ValueError,'deletion',route,root,root,['scripts/test_example.py'])
    def test_publication_not_bypassed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'categories.json').write_text('{"categories":[]}')
            self.assertRaisesRegex(ValueError,'Empty publication',route,root,root,['general/index.json'])

    def test_online_publication(self):
        self.assertEqual(classify(['online/advertisements.json','online/index.json','online/categories/shopping.json']), 'publication')
    def test_online_unknown(self):
        for path in ('online/private.json','online/categories/../private.json','online/scripts/test.py'):
            with self.subTest(path=path): self.assertRaisesRegex(ValueError,'Unauthorized',classify,[path])
    def test_online_mixed(self):
        self.assertRaisesRegex(ValueError,'Mixed',classify,['online/index.json','scripts/validate_public.py'])
    def test_online_not_bypassed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'categories.json').write_text('{"categories":[]}')
            self.assertRaisesRegex(ValueError,'Empty publication',route,root,root,['online/index.json'])
