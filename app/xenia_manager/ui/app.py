"""UI entry point."""

from __future__ import annotations

from .. import APP_NAME
from .. import platform as P


def run(bigscreen: bool = False, uninstall: bool = False) -> int:
    P.ensure_data_dirs()
    from ..hook import setup_logging
    setup_logging("ui")
    try:
        from ..profiles import migrate_to_es
        migrate_to_es()
    except Exception:
        import logging
        logging.getLogger("xenia-manager").exception("settings migration failed")
    from ..sharedcontent import unify_quietly
    moved = unify_quietly()
    from .core import App
    from .screens import Home, UninstallScreen, background_update_check, scan_task

    app = App(APP_NAME, bigscreen)
    app.games = []
    app.push(Home(app))
    if uninstall:
        app.push(UninstallScreen(app))
    else:
        P.INBOX_DIR.mkdir(parents=True, exist_ok=True)
        scan_task(app)
        background_update_check(app)
        if moved and "skipped" in moved:
            app.message("Xenia Edge is open",
                        "Edge keeps its own content folder, so it can't see updates, DLC and saves "
                        "added here. Close Edge and reopen Xenia Manager to move everything into "
                        f"the shared folder.")
        elif moved:
            extra = (f"\n\n{moved['kept_aside']} file(s) existed in both places with different "
                     f"contents; the shared ones were kept and Edge's copies saved in "
                     f"{moved['kept_aside_in']}.") if moved["kept_aside"] else ""
            app.message("Xenia Edge now shares content",
                        f"Edge now uses {moved['to']} like the other Xenia builds, so it sees the "
                        f"same title updates, DLC, saves and gamer profiles. {moved['moved']} file(s) "
                        f"moved from {moved['from']}.{extra}")
    return app.run()
