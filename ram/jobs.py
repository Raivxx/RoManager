"""Hintergrundaufgaben für die Weboberfläche.

Lange Vorgänge (Prüfen, Starten, Import, Browser-Login, Update) laufen in einem eigenen Thread.
Die Oberfläche fragt den Stand regelmäßig ab (job_status), beantwortet Rückfragen (job_answer)
und kann abbrechen (job_cancel). So blockiert kein Aufruf die Oberfläche."""
import itertools, threading, traceback

from . import browser

KEEP_FINISHED = 40


class Job:
    def __init__(self, jid: int, kind: str):
        self.id, self.kind = jid, kind
        self.status = "running"          # running | done | error | cancelled
        self.text, self.pct = "", None
        self.question = None             # offene Ja/Nein-Frage an die Oberfläche
        self.qid = 0                     # Nummer der Frage, damit gleiche Fragen nicht verwechselt werden
        self.result = None
        self.error = ""
        self._cancel = False
        self._answer = None
        self._answered = threading.Event()

    # ----- aus dem Hintergrundthread -----
    def progress(self, text: str, pct=None):
        self.text, self.pct = text, pct

    def cancelled(self) -> bool:
        return self._cancel

    def ask(self, text: str) -> bool:
        """Stellt eine Ja/Nein-Frage und wartet auf die Antwort. Bei Abbruch: False."""
        self._answer = None
        self._answered.clear()
        self.qid += 1
        self.question = text
        try:
            while not self._answered.wait(0.2):
                if self._cancel:
                    return False
            return bool(self._answer)
        finally:
            self.question = None

    # ----- aus der Oberfläche (über Jobs) -----
    def answer(self, value):
        self._answer = value
        self._answered.set()

    def cancel(self):
        self._cancel = True
        self._answered.set()

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status, "text": self.text,
                "pct": self.pct, "question": self.question, "qid": self.qid if self.question else 0,
                "result": self.result if self.status == "done" else None, "error": self.error}


class Jobs:
    def __init__(self):
        self._jobs: dict[int, Job] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def start(self, kind: str, fn) -> int:
        """fn(job) läuft im Hintergrund; sein Rückgabewert wird das Ergebnis der Aufgabe."""
        with self._lock:
            job = Job(next(self._ids), kind)
            self._jobs[job.id] = job
            self._trim()

        def run():
            try:
                job.result = fn(job)
                job.status = "cancelled" if job._cancel else "done"
            except Exception as ex:  # noqa - jede Störung landet als Meldung in der Oberfläche
                browser.log(f"Aufgabe {kind}: {traceback.format_exc()}")
                job.error = str(ex) or ex.__class__.__name__
                job.status = "error"
        threading.Thread(target=run, daemon=True).start()
        return job.id

    def get(self, jid) -> Job | None:
        try:
            return self._jobs.get(int(jid))
        except (TypeError, ValueError):
            return None

    def status(self, jid) -> dict:
        job = self.get(jid)
        if job is None:
            return {"ok": False, "error": "Aufgabe nicht gefunden", "status": "error"}
        return {"ok": True, **job.public()}

    def answer(self, jid, value) -> dict:
        job = self.get(jid)
        if job is None:
            return {"ok": False, "error": "Aufgabe nicht gefunden"}
        job.answer(bool(value))
        return {"ok": True}

    def cancel(self, jid) -> dict:
        job = self.get(jid)
        if job is None:
            return {"ok": False, "error": "Aufgabe nicht gefunden"}
        job.cancel()
        return {"ok": True}

    def _trim(self):
        finished = [j for j in self._jobs.values() if j.status != "running"]
        for job in sorted(finished, key=lambda j: j.id)[:-KEEP_FINISHED]:
            self._jobs.pop(job.id, None)
