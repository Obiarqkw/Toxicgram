"""Toxicgram SDK 1: manual invocation; no Telegram or Toxicgram credentials passed."""
import contextlib
import io
import json
import traceback
import types

SDK_VERSION = "1.0"

class BasePlugin:
    def on_plugin_load(self):
        pass
    def on_event(self, event, context):
        return None
    def on_plugin_unload(self):
        pass

class _Output(io.TextIOBase):
    def __init__(self):
        self.parts = []
        self.size = 0
    def write(self, value):
        value = str(value)
        allowed = max(0, 8192 - self.size)
        if allowed:
            self.parts.append(value[:allowed])
            self.size += min(len(value), allowed)
        return len(value)
    def getvalue(self):
        return "".join(self.parts)

def run_plugin(source, event_json):
    output = _Output()
    instance = None
    success = False
    result = None
    error = ""
    try:
        event = json.loads(event_json)
        if not isinstance(event, dict) or event.get("type") != "manual":
            raise ValueError("Unsupported event")
        module = types.ModuleType("toxic_user_plugin")
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            exec(compile(source, "<toxic-plugin>", "exec"), module.__dict__)
            classes = [obj for obj in module.__dict__.values()
                       if isinstance(obj, type) and obj is not BasePlugin
                       and issubclass(obj, BasePlugin) and obj.__module__ == module.__name__]
            if len(classes) > 1:
                raise ValueError("Use one BasePlugin subclass")
            if classes:
                instance = classes[0]()
                try:
                    instance.on_plugin_load()
                    result = instance.on_event("manual", event)
                finally:
                    instance.on_plugin_unload()
            elif callable(module.__dict__.get("run")):
                result = module.run(event)
            else:
                raise ValueError("Define run(context) or a BasePlugin subclass")
        success = True
    except BaseException as exc:
        error = f"{type(exc).__name__}: {str(exc)[:1000]}"
    try:
        result = str(result)[:4096] if result is not None else ""
    except BaseException:
        result = ""
    return json.dumps({"ok": success, "output": output.getvalue(), "result": result, "error": error}, ensure_ascii=False)
