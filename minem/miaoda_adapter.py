"""Use MineM's closed export tree in place of DeckJSON authoring assets."""
import importlib.util
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote

spec = importlib.util.spec_from_file_location("deck_publisher", Path.cwd() / "subskills/miaoda-publisher/publish.py")
publisher = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = publisher
spec.loader.exec_module(publisher)


def stage(source, staging_root, slug, *, transport):
    if transport != "git":
        raise publisher.PublishError("MineM requires Git transport")
    output = staging_root / "runs" / slug / "output"
    shutil.copytree(source.parent, output)
    for name in ("assets-manifest.yaml", "minem-export-manifest.json", "README.md"):
        (output / name).unlink(missing_ok=True)
    index = output / "index.html"
    player = index.read_text()
    # The platform injects an app-root base. Place native frame documents
    # beside their resources before installing its directory guard.
    for page in output.glob("pages/*/index.html"):
        html = page.read_text()
        base = re.search(r'<base href="([^"]+)">', html)
        if not base:
            continue
        directory = (page.parent / unquote(base[1])).resolve()
        old = page.relative_to(output).as_posix()
        if not directory.is_relative_to(output.resolve()) or old not in player or not directory.is_dir():
            raise publisher.PublishError("Invalid page base")
        target = directory / ("minem-" + page.parent.name + ".html")
        with target.open("x") as stream:
            stream.write(html.replace(base[0], "", 1))
        player = player.replace('"'+old+'"', '"'+target.relative_to(output.resolve()).as_posix()+'"')
        page.unlink()
    index.write_text(player)
    for page in output.rglob("*.html"):
        publisher.miaoda_browser_verification(page, reject_empty_shell=True)
        if page == index or "feishu-deck" in page.read_text():
            publisher.apply_miaoda_readonly_policy(page)
    publisher.apply_miaoda_embed_base_compatibility(output)
    publisher.run_checked([sys.executable, str(publisher.VERIFY_PORTABLE), str(output), "--quiet"], cwd=publisher.PROJECT_ROOT)
    return output, publisher.measure_site(output, enforce_legacy_limits=False)


if __name__ == "__main__":
    publisher.prepare_site = stage
    sys.exit(publisher.main())
