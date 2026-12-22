"""Weather assistant."""


def __getattr__(name):
    if name == "agent":
        from importlib import import_module
        return import_module(".agent", __name__)
    raise AttributeError(name)
