# -*- coding: utf-8 -*-
"""
متجر التطبيقات والالعاب — أداة إضافة تطبيق أو تحديثه في سجل المتجر.

الاستعمال (من مجلد الموقع):
    python play/tools/add_app.py <ملف.apk> [--name اسم] [--developer ناشر]
        [--category فئة] [--desc وصف] [--notes "ما الجديد"]

ما تفعله:
  1. تقرأ من الحزمة نفسها: اسم الحزمة، رقم الإصدار، بصمة مفتاح التوقيع.
  2. تحسب الحجم وبصمة الملف (ليتحقق المستخدم أن الملف لم يُبدَّل).
  3. قفل التوقيع: ترفض أي تحديث موقَّع بمفتاح غير مفتاح الإصدار الأول.
  4. ترفض إصداراً رقمه لا يزيد على الموجود.
  5. تستخرج الأيقونة وتكتب السجل play/catalog.json.

تحتاج مرة واحدة:  pip install androguard

تطبيق الويب (صفحة .html تُثبَّت من المتصفح) يُسجَّل بالأداة نفسها:
    python play/tools/add_app.py downloads/تطبيق.html --id com.x.y --version 2.1.0
        --name اسم --developer ناشر --category فئة --desc وصف --icon downloads/icon-192.png
  لا توقيع له، فقفله رقم الإصدار وحده، والرقم يُشتق من الإصدار (2.1.0 ⟸ 20100).
"""
import argparse, hashlib, json, shutil, sys, datetime
from pathlib import Path

PLAY = Path(__file__).resolve().parent.parent          # مجلد play
SITE = PLAY.parent                                       # جذر الموقع
CATALOG = PLAY / "catalog.json"


def read_apk(path):
    try:
        from loguru import logger
        logger.remove()
    except ImportError:
        pass
    from androguard.core.apk import APK
    a = APK(str(path))
    certs = a.get_certificates_der_v3() or a.get_certificates_der_v2() or [
        a.get_certificate_der(n) for n in a.get_signature_names()]
    if not certs:
        sys.exit("✖ الحزمة غير موقَّعة — لا تُقبل في المتجر.")
    icon = None
    for dpi in (640, 480, 320, 240, 160):
        p = a.get_app_icon(max_dpi=dpi)
        if p and p.endswith(".png"):
            icon = a.get_file(p)
            break
    return {
        "package": a.get_package(),
        "versionCode": int(a.get_androidversion_code()),
        "versionName": a.get_androidversion_name(),
        "label": a.get_app_name(),
        "minSdk": int(a.get_min_sdk_version() or 0),
        "signer": sorted(hashlib.sha256(c).hexdigest() for c in certs),
        "icon": icon,
    }


def read_web(path, o):
    if not (o.id and o.version and o.name):
        sys.exit("✖ تطبيق ويب: اذكر --id و --version و --name")
    parts = [int(x) for x in o.version.split(".")] + [0, 0]
    icon = None
    if o.icon:
        icon = Path(o.icon).resolve().read_bytes()
    return {
        "package": o.id,
        "versionCode": parts[0] * 10000 + parts[1] * 100 + parts[2],
        "versionName": o.version,
        "label": o.name,
        "minSdk": None,
        "signer": [],
        "icon": icon,
    }


def links_of(o):
    """--link «التسمية=المسار» يُفتح · و--download «التسمية=المسار» يُنزَّل."""
    out = []
    for raw, dl in [(x, False) for x in o.link] + [(x, True) for x in o.download]:
        if "=" not in raw:
            sys.exit(f"✖ الرابط «{raw}» يُكتب هكذا: التسمية=المسار")
        label, path = raw.split("=", 1)
        path = path.strip()
        if not path.startswith(("http://", "https://")):
            target = path.split("#")[0]
            if not (SITE / target).exists():
                sys.exit(f"✖ الرابط «{label}»: الملف {target} ليس في الموقع.")
            path = "/" + path.lstrip("/")
        item = {"label": label.strip(), "file": path}
        if dl:
            item["download"] = True
        out.append(item)
    return out


def save(cat, date):
    cat["updated"] = max(cat.get("updated") or "", date)
    CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")


ORDER = ("id", "kind", "name", "developer", "category", "desc", "icon", "minAndroidApi",
         "signer", "version", "live", "links", "history")


def tidy(app):
    t = {k: app[k] for k in ORDER if k in app}
    app.clear(); app.update(t)


def set_icon(app, package, data, suffix):
    icon = PLAY / "icons" / f"{package}{suffix}"
    icon.parent.mkdir(exist_ok=True)
    icon.write_bytes(data)
    app["icon"] = "icons/" + icon.name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apk", nargs="?")
    ap.add_argument("--name")
    ap.add_argument("--developer")
    ap.add_argument("--category")
    ap.add_argument("--desc")
    ap.add_argument("--notes", default="")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--id", help="لتطبيق الويب ولـ--meta: معرّفه")
    ap.add_argument("--version", help="لتطبيق الويب: رقم إصداره مثل 2.1.0")
    ap.add_argument("--icon", help="لتطبيق الويب: صورة أيقونته")
    ap.add_argument("--link", action="append", default=[], help="رابط يُفتح: التسمية=المسار")
    ap.add_argument("--download", action="append", default=[], help="رابط يُنزَّل: التسمية=المسار")
    ap.add_argument("--live", help="ملف إصدار حيّ يقرأ منه المتجر الرقم والتاريخ، مثل downloads/version.json")
    ap.add_argument("--meta", action="store_true",
                    help="يحدّث الاسم والوصف والفئة والروابط لتطبيق موجود بلا إصدار جديد")
    o = ap.parse_args()

    cat = json.loads(CATALOG.read_text(encoding="utf-8"))

    # ── تحديث الوصف وحده : لا يمسّ الإصدار ولا التوقيع ──
    if o.meta:
        app = next((x for x in cat["apps"] if x["id"] == o.id), None)
        if not app:
            sys.exit(f"✖ لا تطبيق بالمعرّف {o.id}")
        for key, val in (("name", o.name), ("developer", o.developer),
                         ("category", o.category), ("desc", o.desc)):
            if val:
                app[key] = val
        if o.link or o.download:
            app["links"] = links_of(o)
        if o.live:
            if not (SITE / o.live).exists():
                sys.exit(f"✖ ملف الإصدار {o.live} ليس في الموقع.")
            app["live"] = "/" + o.live.lstrip("/")
        tidy(app)
        save(cat, o.date)
        print(f"✔ {app['name']} — حُدِّث وصفه في المتجر.")
        return

    if not o.apk:
        sys.exit("✖ اذكر ملف التطبيق، أو --meta مع --id")
    src = Path(o.apk).resolve()
    web = src.suffix.lower() == ".html"
    if web:
        try:
            src.relative_to(SITE)
        except ValueError:
            sys.exit("✖ تطبيق الويب يُنشر من داخل الموقع: ضع صفحته فيه أولا.")
    info = read_web(src, o) if web else read_apk(src)
    data = src.read_bytes()

    # الملف داخل الموقع يُشار إليه في مكانه، والخارجي يُنسخ إلى play/apks
    try:
        rel = src.relative_to(SITE)
    except ValueError:
        dest = PLAY / "apks" / f"{info['package']}-{info['versionCode']}.apk"
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(src, dest)
        rel = dest.relative_to(SITE)

    app = next((x for x in cat["apps"] if x["id"] == info["package"]), None)

    if app:
        if app["signer"] != info["signer"]:
            sys.exit("✖ رُفض: مفتاح التوقيع يختلف عن مفتاح الإصدار الأول. "
                     "هذه ليست نسخة من صاحب التطبيق نفسه.")
        if info["versionCode"] <= app["version"]["code"]:
            sys.exit(f"✖ رُفض: رقم الإصدار {info['versionCode']} لا يزيد على "
                     f"الموجود {app['version']['code']}.")
        app["history"].insert(0, {k: app["version"][k] for k in ("name", "code", "date", "notes")})
    else:
        if not o.developer:
            sys.exit("✖ تطبيق جديد: اذكر الناشر بـ --developer")
        app = {"id": info["package"], "signer": info["signer"], "history": []}
        cat["apps"].append(app)
    if web:
        app["kind"] = "web"

    for key, val in (("name", o.name), ("developer", o.developer),
                     ("category", o.category), ("desc", o.desc)):
        if val:
            app[key] = val
    app.setdefault("name", info["label"])
    app.setdefault("category", "أدوات")
    app.setdefault("desc", "")
    if info["minSdk"] is not None:
        app["minAndroidApi"] = info["minSdk"]
    app["version"] = {
        "name": info["versionName"], "code": info["versionCode"],
        "date": o.date, "notes": o.notes, "file": "/" + rel.as_posix(),
    }
    # تطبيق الويب صفحة حيّة تتبدّل ⟸ لا حجم ولا بصمة تُثبَّت له
    if not web:
        app["version"]["size"] = len(data)
        app["version"]["sha256"] = hashlib.sha256(data).hexdigest()
    if o.link or o.download:
        app["links"] = links_of(o)
    if info["icon"]:
        suffix = Path(o.icon).suffix.lower() if (web and o.icon) else ".png"
        set_icon(app, info["package"], info["icon"], suffix)
    tidy(app)
    save(cat, o.date)
    print(f"✔ {app['name']} — الإصدار {info['versionName']} ({info['versionCode']}) سُجِّل في المتجر.")


if __name__ == "__main__":
    main()
