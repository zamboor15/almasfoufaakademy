/**
 * متجر التطبيقات والالعاب — مستقبِل الرفع (سكربت غوغل، يُنشر تطبيق ويب من حساب صاحب المتجر)
 *
 * يتسلّم ملف المطوّر قطعا (8 م.ب لكل قطعة) فيحفظ كل قطعة، ثم يجمعها ملفا واحدا
 * في مجلد «طلبات متجر التطبيقات والالعاب» في درايف صاحب المتجر، ويرسل إليه بريدا
 * فيه بيانات الطلب ورابط الملف. لا يُعطى المتصفح أي مفتاح: الجمع كله هنا.
 *
 * النشر: script.google.com ← مشروع جديد ← الصق هذا الملف ← نشر ← نشر جديد ←
 *        النوع «تطبيق ويب» · التنفيذ باسم «أنا» · من يصل «أي شخص» ← امنح الإذن ← انسخ الرابط.
 */

const FOLDER_NAME = 'طلبات متجر التطبيقات والالعاب';
const MAX_BYTES = 150 * 1024 * 1024;       // أكبر ملف يُقبل
const MAX_PARTS = 25;                       // 25 × 8 م.ب

function doGet() {
  return out_({ ok: true, store: FOLDER_NAME });
}

function doPost(e) {
  try {
    const d = JSON.parse(e.postData.contents);
    if (!/^[a-z0-9]{20,40}$/.test(d.id || '')) throw 'معرّف الطلب غير صالح';
    if (d.op === 'chunk') return out_(chunk_(d));
    if (d.op === 'finish') return out_(finish_(d));
    throw 'عملية مجهولة';
  } catch (x) {
    return out_({ ok: false, error: String(x) });
  }
}

function out_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

function root_() {
  const it = DriveApp.getFoldersByName(FOLDER_NAME);
  return it.hasNext() ? it.next() : DriveApp.createFolder(FOLDER_NAME);
}

function parts_(id, create) {
  const root = root_();
  const it = root.getFoldersByName('.قطع-' + id);
  if (it.hasNext()) return it.next();
  return create ? root.createFolder('.قطع-' + id) : null;
}

function chunk_(d) {
  const i = Number(d.index);
  if (!(i >= 0 && i < MAX_PARTS)) throw 'رقم القطعة خارج الحد';
  const folder = parts_(d.id, true);
  const name = 'p' + ('00' + i).slice(-3);
  const old = folder.getFilesByName(name);
  while (old.hasNext()) old.next().setTrashed(true);        // إعادة القطعة بعد انقطاع
  folder.createFile(Utilities.newBlob(Utilities.base64Decode(d.data), 'application/octet-stream', name));
  return { ok: true, index: i };
}

function finish_(d) {
  const folder = parts_(d.id, false);
  if (!folder) throw 'لم تصل قطع لهذا الطلب';
  const files = [];
  const it = folder.getFiles();
  while (it.hasNext()) files.push(it.next());
  files.sort((a, b) => a.getName() < b.getName() ? -1 : 1);
  if (files.length !== Number(d.parts)) throw 'وصلت ' + files.length + ' قطعة من ' + d.parts;
  const total = files.reduce((s, f) => s + f.getSize(), 0);
  if (total !== Number(d.size)) throw 'الحجم الواصل لا يطابق حجم الملف';
  if (total > MAX_BYTES) throw 'الملف أكبر من الحد';

  const det = d.details || {};
  const safe = s => String(s || '').replace(/[\\/:*?"<>|\n\r]/g, ' ').slice(0, 80);
  const name = safe(det['الاسم']) + ' — ' + safe(det['الناشر']) + ' — ' + safe(d.name);

  // جمع القطع ملفا واحدا برفع مستأنَف من هنا، فلا يُحمَّل الملف كله في الذاكرة
  const token = ScriptApp.getOAuthToken();
  const start = UrlFetchApp.fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable', {
    method: 'post',
    contentType: 'application/json; charset=UTF-8',
    headers: { Authorization: 'Bearer ' + token, 'X-Upload-Content-Length': String(total) },
    payload: JSON.stringify({ name: name, parents: [root_().getId()] }),
    muteHttpExceptions: true,
  });
  const session = start.getHeaders()['Location'] || start.getHeaders()['location'];
  if (!session) throw 'تعذّر بدء الجمع: ' + start.getResponseCode();

  let offset = 0, fileId = null;
  files.forEach(f => {
    const bytes = f.getBlob().getBytes();
    const r = UrlFetchApp.fetch(session, {
      method: 'put',
      contentType: 'application/octet-stream',
      headers: { 'Content-Range': 'bytes ' + offset + '-' + (offset + bytes.length - 1) + '/' + total },
      payload: bytes,
      muteHttpExceptions: true,
    });
    offset += bytes.length;
    const code = r.getResponseCode();
    if (code === 200 || code === 201) fileId = JSON.parse(r.getContentText()).id;
    else if (code !== 308) throw 'تعذّر الجمع: ' + code;
  });
  if (!fileId) throw 'لم يكتمل الجمع';
  folder.setTrashed(true);

  const file = DriveApp.getFileById(fileId);
  const lines = Object.keys(det).map(k => k + ': ' + det[k]);
  lines.push('الملف: ' + d.name + ' (' + (total / 1048576).toFixed(1) + ' م.ب)');
  lines.push('رابطه في درايف: ' + file.getUrl());
  root_().createFile(name + '.txt', lines.join('\n'), 'text/plain');
  MailApp.sendEmail(Session.getEffectiveUser().getEmail(),
    'طلب نشر في متجر التطبيقات والالعاب — ' + safe(det['الاسم']),
    lines.join('\n'));
  return { ok: true };
}
