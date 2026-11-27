"""Publish an approved local bundle through the inspected Xray browser UI."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .jira_browser import validate_issue_url


def contents(step, index, total, bundle):
    action = "{color:#00875a}*" + step["action"] + "*{color}"
    data = step["data"]
    result = step["expected_result"]
    if index == 0:
        result = "PENDIENTE REVISIÓN QA\n\n" + result
    for im in step["images"]:
        name = bundle.get("attachment_prefix", "ric-2027-") + im["file"]
        if im.get("target", "expected_result") == "data":
            data += f"\n\n!{name}|width=700!\nEvidencia aportada por QA."
        else:
            result += f"\n\n!{name}|width=700!\nPDF funcional, página {im.get('source_page', '-')}."
    if index == total - 1:
        result += "\n\nRevisión QA: Pendiente"
    return action, data, result


def fill_field(page, label, text):
    holder = page.locator(".text-field-holder").filter(
        has=page.locator(f'[data-testid="raven-open-text-editor-{label}"]')
    )
    opener = holder.locator(f'[data-testid="raven-open-text-editor-{label}"]')
    if opener.is_visible():
        opener.click()
    text_button = holder.get_by_role("button", name="Text", exact=True)
    text_button.wait_for(state="visible", timeout=15000)
    text_button.click()
    area = holder.locator("textarea")
    area.wait_for(state="visible", timeout=15000)
    area.fill(text)
    # Commit the wiki editor before moving to the next field.
    holder.locator(".field-header").click()


def reach_end(page):
    grid = page.locator("#raven-teststeps-editor .ReactVirtualized__Grid").first
    grid.wait_for(state="attached", timeout=30000)
    for _ in range(8):
        grid.evaluate("""e => {
            e.scrollTop = e.scrollHeight;
            e.scrollIntoView({block:'end',behavior:'instant'});
        }""")
        page.wait_for_timeout(700)
        if page.locator("#raven-add-step-overall-bottom-button").count():
            return
    raise RuntimeError("No se ha alcanzado el final de la lista de pasos; no se crea contenido.")


def verify_saved(page, step, index, prefix="ric-2027-"):
    page.get_by_test_id("raven-expand-all-steps-button").click()
    reach_end(page)
    row = page.locator(f'[data-index="{index}"] .step-container')
    row.get_by_text(step["action"], exact=True).wait_for(timeout=30000)
    result = row.get_by_test_id("Expected Result-view")
    result.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
    page.wait_for_function(
        """({index, expected, data, dataImages}) => {
        const row=document.querySelector('[data-index="'+index+'"] .step-container');
        if(!row) return false;
        const result=row.querySelector('[data-testid="Expected Result-view"]');
        const input=row.querySelector('[data-testid="Data-view"]');
        const norm=s=>s.replace(/\\s+/g,' ').trim();
        return result && input && norm(result.innerText).includes(norm(expected)) &&
            (dataImages ? norm(input.innerText).startsWith(norm(data)) : norm(input.innerText)===norm(data));
    }""",
        arg={
            "index": index,
            "expected": step["expected_result"],
            "data": step["data"],
            "dataImages": any(im.get("target") == "data" for im in step["images"]),
        },
        timeout=30000,
    )
    for field, target in [("Data", "data"), ("Expected Result", "expected_result")]:
        count = sum(im.get("target", "expected_result") == target for im in step["images"])
        if not count:
            continue
        page.wait_for_function(
            """({index,count,prefix,field}) => {
            const e=document.querySelector('[data-index="'+index+'"] [data-testid="'+field+'-view"]');
            if(!e) return false;
            const imgs=[...e.querySelectorAll('img')].filter(x=>x.src.includes(prefix));
            return imgs.length===count && imgs.every(x=>x.complete && x.naturalWidth>0);
        }""",
            arg={"index": index, "count": count, "prefix": prefix, "field": field},
            timeout=30000,
        )


def main():
    ap = argparse.ArgumentParser(description="Carga local del TC aprobado en Xray")
    ap.add_argument("--url", type=validate_issue_url, required=True)
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--upload-assets", action="store_true")
    ap.add_argument("--limit", type=int, default=1)
    args = ap.parse_args()
    bundle_path = args.bundle.resolve()
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    prefix = bundle.get("attachment_prefix", "ric-2027-")
    digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    base = Path(__file__).resolve().parents[2]
    local = base / ".local/jira-browser"
    issue = args.url.rsplit("/", 1)[-1]
    ledger_path = local / f"{issue}-publish.json"
    ledger = (
        json.loads(ledger_path.read_text(encoding="utf-8"))
        if ledger_path.exists()
        else {"bundle_sha256": digest, "completed": 0, "assets_uploaded": False}
    )
    if ledger["bundle_sha256"] != digest:
        raise RuntimeError("El contenido del paquete ha cambiado desde la carga anterior.")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(local / "profile"),
            channel="msedge",
            headless=False,
            viewport={"width": 1500, "height": 1000},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
            page.locator("#raven-teststeps-editor[initialized=true]").wait_for(timeout=60000)
            page.wait_for_timeout(12000)
            if issue not in page.title():
                raise RuntimeError("No se ha verificado el ticket de destino.")
            if (
                ledger["completed"] == 0
                and "There are no steps defined."
                not in page.locator("#raven-teststeps-editor").inner_text()
            ):
                raise RuntimeError(
                    "El ticket ya contiene pasos. Se detiene para no duplicar contenido."
                )
            if ledger["completed"]:
                page.get_by_test_id("raven-expand-all-steps-button").click()
                reach_end(page)
                page.wait_for_timeout(1500)
                indices = page.locator("[data-index]:has(.step-container)").evaluate_all(
                    'els=>els.map(e=>Number(e.getAttribute("data-index")))'
                )
                actual_count = max(indices, default=-1) + 1
                if actual_count not in (ledger["completed"], ledger["completed"] + 1):
                    raise RuntimeError(
                        "El número de pasos de Jira ha cambiado; se detiene la carga."
                    )
                verify_saved(page, bundle["steps"][actual_count - 1], actual_count - 1, prefix)
                if actual_count == ledger["completed"] + 1:
                    ledger["completed"] = actual_count
                    ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
                    print(
                        f"Paso recuperado tras verificar guardado anterior: {actual_count}",
                        flush=True,
                    )
            if args.upload_assets and not ledger["assets_uploaded"]:
                import shutil

                upload_dir = local / "uploads"
                upload_dir.mkdir(exist_ok=True)
                assets = sorted({im["file"] for s in bundle["steps"] for im in s["images"]})
                files = []
                for name in assets:
                    src = bundle_path.parent / name
                    dst = upload_dir / (prefix + name)
                    shutil.copy2(src, dst)
                    files.append(str(dst))
                if files:
                    with page.expect_file_chooser() as chooser:
                        page.locator("#attachment-browse-button").click()
                    chooser.value.set_files(files)
                for f in files:
                    page.locator("#attachmentmodule").get_by_text(
                        Path(f).name, exact=True
                    ).first.wait_for(timeout=60000)
                ledger["assets_uploaded"] = True
                ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
                print(f"Imágenes adjuntadas: {len(files)}", flush=True)
            if not ledger["assets_uploaded"]:
                raise RuntimeError("Faltan las imágenes. Ejecuta primero con --upload-assets.")
            start = ledger["completed"]
            end = min(start + args.limit, len(bundle["steps"]))
            for i in range(start, end):
                if i == 0:
                    page.locator("#raven-add-step-overall-empty-test-button").click()
                    page.get_by_test_id("raven-create-step-no-steps").click()
                else:
                    # Only use a button observed in the live toolbar.
                    page.locator("#raven-add-step-overall-bottom-button").click()
                    page.get_by_role("menuitem", name="New", exact=True).click()
                action, data, result = contents(bundle["steps"][i], i, len(bundle["steps"]), bundle)
                fill_field(page, "Action", action)
                fill_field(page, "Data", data)
                fill_field(page, "Expected Result", result)
                page.get_by_test_id("raven-create-test-step").click()
                page.get_by_test_id("raven-create-test-step").wait_for(
                    state="hidden", timeout=30000
                )
                # Persist only after a reload confirms that the new step was saved.
                page.reload(wait_until="domcontentloaded")
                page.locator("#raven-teststeps-editor[initialized=true]").wait_for(timeout=60000)
                verify_saved(page, bundle["steps"][i], i, prefix)
                ledger["completed"] = i + 1
                ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
                print(f"Paso guardado y verificado: {i + 1}/{len(bundle['steps'])}", flush=True)
            page.screenshot(path=str(local / f"{issue}-published.png"), full_page=True)
            (local / f"{issue}-published-html.txt").write_text(
                page.locator("#raven-teststeps-editor").evaluate("(e)=>e.outerHTML"),
                encoding="utf-8",
            )
            print("Carga completada hasta el paso " + str(ledger["completed"]), flush=True)
        except Exception:
            page.screenshot(path=str(local / f"{issue}-publish-error.png"), full_page=True)
            (local / f"{issue}-publish-error.html").write_text(
                page.locator("body").inner_html(), encoding="utf-8"
            )
            raise
        finally:
            ctx.close()


if __name__ == "__main__":
    main()
