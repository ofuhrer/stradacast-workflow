"""Serve only the viewer build and its public feed over loopback."""

from aiohttp import web


def application(dist, feed):
    if not (dist / "index.html").is_file():
        raise ValueError("Build the viewer first with npm ci && npm run build")
    if not (feed / "catalog.json").is_file():
        raise ValueError("No published catalogue. Run the workflow first.")
    app = web.Application()

    async def home(request):
        if "feed" not in request.query:
            raise web.HTTPFound("/?feed=/feed/catalog.json")
        return web.FileResponse(dist / "index.html")

    async def asset(request):
        path = feed / request.match_info["file"]
        if path.is_symlink() or not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(
            path,
            headers={
                "Cache-Control": "no-store"
                if path.name == "catalog.json"
                else "public, max-age=31536000, immutable"
            },
        )

    app.router.add_get("/", home)
    app.router.add_get(r"/feed/{file:catalog\.json|[a-z0-9-]+\.arrow\.bin}", asset)
    app.router.add_static("/", dist, show_index=False)
    return app


def serve(dist, feed, port):
    web.run_app(application(dist, feed), host="127.0.0.1", port=port, access_log=None)
