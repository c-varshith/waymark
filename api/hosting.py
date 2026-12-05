"""SPA hosting with API and WebSocket paths reserved."""
from pathlib import Path
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles
from common.config import ROOT

STATIC_DIR = ROOT / 'web' / 'dist'


class SiteFiles(StaticFiles):
    def __init__(self):
        super().__init__(directory=None, check_dir=False)

    async def __call__(self, scope, receive, send):
        path = scope['path'].lstrip('/')
        if path == 'api' or path.startswith('api/') or path == 'ws' or path.startswith('ws/'):
            if scope['type'] == 'websocket':
                await send({'type': 'websocket.close', 'code': 1008})
            else:
                await JSONResponse({'detail': 'Not Found'}, status_code=404)(scope, receive, send)
            return
        if scope['type'] != 'http':
            await send({'type': 'websocket.close', 'code': 1008})
            return
        if not STATIC_DIR.is_dir() or not (STATIC_DIR / 'index.html').is_file():
            await JSONResponse({'detail': 'Frontend is not built.'}, status_code=503)(scope, receive, send)
            return
        static = StaticFiles(directory=STATIC_DIR, html=True)
        try:
            response = await static.get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or Path(path).suffix:
                raise
            response = await static.get_response('index.html', scope)
        await response(scope, receive, send)
