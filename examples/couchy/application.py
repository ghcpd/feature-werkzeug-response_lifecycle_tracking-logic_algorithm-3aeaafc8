import logging
import time

from couchdb.client import Server
from werkzeug.exceptions import HTTPException
from werkzeug.exceptions import NotFound
from werkzeug.middleware.shared_data import SharedDataMiddleware
from werkzeug.wrappers import Request
from werkzeug.wsgi import ClosingIterator

from . import views
from .models import URL
from .utils import local
from .utils import local_manager
from .utils import STATIC_PATH
from .utils import url_map

logger = logging.getLogger(__name__)


class Couchy:
    def __init__(self, db_uri):
        local.application = self

        server = Server(db_uri)
        try:
            db = server.create("urls")
        except Exception:
            db = server["urls"]
        self.dispatch = SharedDataMiddleware(self.dispatch, {"/static": STATIC_PATH})

        URL.db = db

    def dispatch(self, environ, start_response):
        local.application = self
        request = Request(environ)
        local.url_adapter = adapter = url_map.bind_to_environ(environ)
        request_start = time.monotonic()
        try:
            endpoint, values = adapter.match()
            handler = getattr(views, endpoint)
            response = handler(request, **values)
        except NotFound:
            response = views.not_found(request)
            response.status_code = 404
        except HTTPException as e:
            response = e

        def log_request_lifecycle():
            duration_ms = (time.monotonic() - request_start) * 1000
            bytes_out = closing_iter.bytes_sent
            logger.info(
                "%s %s -> %s (%.1fms, %d bytes)",
                request.method,
                request.path,
                getattr(response, "status_code", "?"),
                duration_ms,
                bytes_out,
            )

        closing_iter = ClosingIterator(
            response(environ, start_response),
            [local_manager.cleanup, log_request_lifecycle],
        )
        return closing_iter

    def __call__(self, environ, start_response):
        return self.dispatch(environ, start_response)
