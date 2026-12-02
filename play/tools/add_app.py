# -*- coding: utf-8 -*-
"""
فاضل بلي — أداة إضافة تطبيق أو تحديثه في سجل المتجر.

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("--name")
    ap.add_argument("--developer")
    ap.add_argument("--category")
    ap.add_argument("--desc")
    ap.add_argument("--notes", default="")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--id", help="لتطبيق الويب: معرّفه")
    ap.add_argument("--version", help="لتطبيق الويب: رقم إصداره مثل 2.1.0")
    ap.add_argument("--icon", help="لتطبيق الويب: صورة أيقونته png")
    o = ap.parse_args()

    src = Path(o.apk).resolve()
    web = src.suffix.lower() == ".html"
    if web:
        try:
            src.relative_to(SITE)
        except ValueError:
            sys.exit("✖ تطبيق الويب يُنشر من داخل الموقع: ضع صفحته فيه أولا.")
    info = read_web(src, o) if web else read_apk(src)
    data = src.read_bytes()
    sha = hashlib.sha256(data).hexdigest()

    # الملف داخل الموقع يُشار إليه في مكانه، والخارجي يُنسخ إلى play/apks
    try:
        rel = src.relative_to(SITE)
    except ValueError:
        dest = PLAY / "apks" / f"{info['package']}-{info['versionCode']}.apk"
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(src, dest)
        rel = dest.relative_to(SITE)

    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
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
    order = ("id", "kind", "name", "developer", "category", "desc", "icon", "minAndroidApi",
             "signer", "version", "history")
    if info["minSdk"] is not None:
        app["minAndroidApi"] = info["minSdk"]
    app["version"] = {
        "name": info["versionName"], "code": info["versionCode"],
        "date": o.date, "notes": o.notes,
        "file": "/" + rel.as_posix(), "size": len(data), "sha256": sha,
    }
    if info["icon"]:
        icon = PLAY / "icons" / f"{info['package']}.png"
        icon.parent.mkdir(exist_ok=True)
        icon.write_bytes(info["icon"])
        app["icon"] = "icons/" + icon.name
    tidy = {k: app[k] for k in order if k in app}
    app.clear(); app.update(tidy)

    cat["updated"] = max(cat.get("updated") or "", o.date)
    CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
    print(f"✔ {app['name']} — الإصدار {info['versionName']} ({info['versionCode']}) سُجِّل في المتجر.")


if __name__ == "__main__":
    main()
