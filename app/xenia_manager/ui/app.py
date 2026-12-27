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
    try:
        from ..profiles import fold_global_license
        fold_global_license()
    except Exception:
        pass
    from ..sharedcontent import unify_quietly
    moved = unify_quietly()
    from ..autologin import apply_quietly as autologin_quietly
    autologin_quietly()
    from .core import App
    from .screens import WhatsNewScreen, Home, UninstallScreen, background_update_check, font_in_background, scan_task

    app = App(APP_NAME, bigscreen)
    app.games = []
    app.push(Home(app))
    if uninstall:
        app.push(UninstallScreen(app))
    else:
        try:
            from .. import content
            content.prepare_inbox()
        except OSError:
            pass
        scan_task(app)
        background_update_check(app)
        font_in_background(app)
        from .. import whatsnew
        if whatsnew.seen() is None:
            whatsnew.mark_seen()                    # first start: nothing to compare with
        else:
            new = whatsnew.pending()
            whatsnew.mark_seen()
            if new:
                app.push(WhatsNewScreen(app, new))
        if moved and moved.get("skipped"):
            app.message("Close Xenia first",
                        f"{moved['skipped']}. Started on its own, it keeps a separate content folder, so it "
                        "can't see the updates, DLC, saves and gamer profiles here. Close it and reopen "
                        "Xenia Manager to move everything into the shared folder.")
        elif moved and moved["moved"]:
            extra = (f"\n\n{moved['kept_aside']} file(s) existed in both places with different "
                     f"contents; the shared ones were kept and the others saved in "
                     f"{moved['kept_aside_in']}.") if moved["kept_aside"] else ""
            app.message("Every Xenia now shares content",
                        f"Edge, Canary and Netplay now all use {moved['to']}, even when started on their "
                        f"own, so they see the same title updates, DLC, saves and gamer profiles. "
                        f"{moved['moved']} file(s) moved from {moved['from']}.{extra}")
    return app.run()
