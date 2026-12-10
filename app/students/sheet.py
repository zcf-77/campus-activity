from io import BytesIO
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.common.errors import BusinessError
from app.common.v2 import digest, preview, verify
from app.db import get_db
from . import service
from .repository import IDENTITY

TITLES = ("学号", "姓名", "学院", "专业", "班级", "入学年份")


def template():
    book = Workbook()
    sheet = book.active
    sheet.title = "学生档案"
    sheet.append(TITLES)
    for col in "ABCDEF":
        sheet.column_dimensions[col].width = 23
        sheet.column_dimensions[col].number_format = "@"
    sheet.freeze_panes = "A2"
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    return stream


def read_sheet(raw):
    with ZipFile(BytesIO(raw)) as source:
        if (sum(x.file_size for x in source.infolist()) > 16 * 1024 * 1024
                or any(x.startswith("xl/externalLinks/") or "vbaProject" in x for x in source.namelist())):
            raise BusinessError("FILE02")
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False)
    try:
        if len(book.sheetnames) != 1 or not book.worksheets:
            raise BusinessError("USR04", {"file": "仅支持单工作表"})
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        rows = sheet.iter_rows()
        if tuple(c.value for c in next(rows, ())) not in (TITLES,TITLES[:-1]):
            raise BusinessError("USR04", {"file": "表头与模板不一致"})
        entries = []
        for number, cells in enumerate(rows, 2):
            if not any(c.value is not None and str(c.value).strip() for c in cells):
                continue
            if len(entries) >= 500:
                raise BusinessError("USR04", {"file": "最多导入 500 条数据"})
            entries.append((number, cells))
        if not entries:
            raise BusinessError("USR04", {"file": "没有可导入的数据"})
        return entries
    finally:
        book.close()


def parse(file, token=None):
    raw = file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise BusinessError("FILE01")
    if not file.filename.lower().endswith(".xlsx"):
        raise BusinessError("FILE02")
    fingerprint = {"action": "import", "file": digest(raw)}
    if token is not None:
        verify(token, fingerprint)
    try:
        entries = read_sheet(raw)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, TypeError, IndexError,
            SyntaxError, OSError, OverflowError) as exc:
        raise BusinessError("FILE02") from exc
    rows, errors, seen = [], [], {}
    db = get_db()
    for number, cells in entries:
        try:
            if len(cells) > 6 or any(c.value is not None and c.data_type not in ("s", "inlineStr") for c in cells):
                raise BusinessError("USR04", {"row": "请使用纯文本，不支持数字或公式"})
            row = service.validate(dict(zip(IDENTITY, (c.value for c in cells))))
            no = row["student_no"]
            service.unique(db, {"account":no})
            no = no.casefold()
            if no in seen:
                raise BusinessError("USR04", {"student_no": f"与第 {seen[no]} 行重复"})
            seen[no] = number
            if token is None and db.execute("SELECT 1 FROM users WHERE account=? OR student_no=?", (no, no)).fetchone():
                raise BusinessError("USR03", {"student_no": f"学号 {no} 已存在"})
            rows.append(row)
        except BusinessError as exc:
            field, message = next(iter(exc.errors.items()), ("row", exc.message))
            errors.append({"row": number, "field": field, "message": message})
    if errors:
        raise BusinessError("USR04", {"rows": errors})
    if token is not None:
        return service.create(rows, fingerprint, batch=True)
    return {"count": len(rows), "items": rows, "preview_token": preview(fingerprint)}
