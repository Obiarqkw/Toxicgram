import json
import unittest
from toxicgram_plugin import run_plugin

class PluginSDKTests(unittest.TestCase):
    def invoke(self, source, event='{"type":"manual"}'):
        return json.loads(run_plugin(source,event))
    def test_lifecycle(self):
        p=self.invoke("""from toxicgram_plugin import BasePlugin
class Example(BasePlugin):
    def on_plugin_load(self):
        print("load")
    def on_event(self,event,context):
        print(event)
        return sum(range(1,11))
    def on_plugin_unload(self):
        print("unload")
""")
        self.assertTrue(p["ok"])
        self.assertEqual(p["result"],"55")
        self.assertEqual(p["output"],"load\nmanual\nunload\n")
    def test_errors_and_cleanup(self):
        p=self.invoke("""from toxicgram_plugin import BasePlugin
class Example(BasePlugin):
    def on_event(self,event,context):
        raise ValueError("test")
    def on_plugin_unload(self):
        print("unload")
""")
        self.assertFalse(p["ok"])
        self.assertIn("ValueError",p["error"])
        self.assertEqual(p["output"],"unload\n")
    def test_function(self):
        p=self.invoke("def run(context): return context['type']")
        self.assertTrue(p["ok"])
        self.assertEqual(p["result"],"manual")
    def test_bounds(self):
        p=self.invoke("def run(context):\n print('x'*9000)\n return 'y'*5000")
        self.assertEqual(len(p["output"]),8192)
        self.assertEqual(len(p["result"]),4096)
    def test_invalid_event(self):
        self.assertFalse(self.invoke("print('not run')",'{"type":"message"}')["ok"])
    def test_invalid_source(self):
        self.assertFalse(self.invoke("def broken(")["ok"])

if __name__=="__main__":
    unittest.main()
