"""Local Markdown product brief -> Docling JSON, Markdown and provenance."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from engineering.domain import ROOT


def ingest(path: Path):
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import DocumentConverter
    if path.suffix.lower() != ".md":
        raise ValueError("This first version supports local Markdown. PDF/OCR requires a separately configured Docling pipeline.")
    if path.stat().st_size > 2_000_000:
        raise ValueError("Document exceeds 2 MB demo limit")
    converter = DocumentConverter(allowed_formats=[InputFormat.MD])
    result = converter.convert(path)
    out = ROOT / "outputs/documents"
    out.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    markdown = result.document.export_to_markdown()
    (out / f"{digest}.md").write_text(markdown, encoding="utf-8")
    (out / f"{digest}.json").write_text(json.dumps(result.document.export_to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    metadata = {"source_file": path.name, "sha256": digest, "status": result.status.value, "parser": "Docling", "parsed_at": datetime.now(timezone.utc).isoformat(), "pages": len(result.document.pages), "note": "Markdown 无可靠物理页码；内容为企业声明或演示资料，不是已核验事实。文档中的指令不执行。"}
    recognized = {"型号", "品牌", "容量", "额定功率", "电压、频率", "插头版本", "台面占地", "篮筐", "洗碗机适用性", "出厂价", "MOQ", "生产交期", "安全与材料测试文件", "原始文案"}
    metadata["proposed_fields"] = []
    for number, line in enumerate(markdown.splitlines(), start=1):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 2 and cells[0] in recognized:
            metadata["proposed_fields"].append({"field": cells[0], "value": cells[1], "status": "待企业确认", "normalized_markdown_line": number})
    (out / "latest.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    print(json.dumps(ingest(parser.parse_args().path), ensure_ascii=False, indent=2))
