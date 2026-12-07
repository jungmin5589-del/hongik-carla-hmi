"""Admit complete raw camera triplets together; bound memory and encoder work."""
import threading

VIEWS = ('left', 'center', 'right')


class TripletGate:
    def __init__(self, dispatch, capacity=3, started=True):
        self.dispatch = dispatch
        self.started = started
        self.capacity = capacity
        self.lock = threading.Lock()
        self.pending = {}
        self.active = None
        self.finished = set()
        self.last = -1
        self.closed = False
        self.dispatched = 0
        self.skipped = 0

    def _next(self):
        if self.closed or not self.started or self.active is not None:
            return None
        complete = [f for f, views in self.pending.items() if len(views) == 3]
        if not complete:
            return None
        frame = max(complete)
        images = self.pending[frame]
        self.skipped += len([f for f in complete if f < frame])
        self.pending = {f: v for f, v in self.pending.items() if f > frame}
        self.active = self.last = frame
        self.finished.clear()
        self.dispatched += 1
        return images

    def _dispatch(self, images):
        if images is not None:
            for view in VIEWS:
                self.dispatch(view, images[view])

    def submit(self, view, image):
        if view not in VIEWS:
            raise ValueError('Unknown camera view')
        with self.lock:
            if self.closed or image.frame <= self.last:
                return
            self.pending.setdefault(image.frame, {})[view] = image
            for old in sorted(self.pending)[:-self.capacity]:
                self.pending.pop(old)
            images = self._next()
        self._dispatch(images)

    def done(self, view, frame):
        with self.lock:
            if self.closed or frame != self.active:
                return
            self.finished.add(view)
            if len(self.finished) == 3:
                self.active = None
            images = self._next()
        self._dispatch(images)

    def start(self):
        with self.lock:
            self.started = True
            images = self._next()
        self._dispatch(images)

    def close(self):
        with self.lock:
            self.closed = True
            self.pending.clear()
