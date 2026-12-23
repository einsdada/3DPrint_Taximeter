from . import __version__


def web_version(request):
    return {"web_version": __version__}
