"""Render verified research evidence for download."""

from io import BytesIO
from textwrap import wrap

from reportlab.pdfgen import canvas

from app.research.evidence import Answer


def markdown(title: str, answer: Answer) -> str:
    escaped = ' '.join(title.split())
    lines = [f'# {escaped}', '']
    if answer.abstained:
        lines.append('Insufficient evidence in the selected workspace documents.')
    for index, item in enumerate(answer.findings, 1):
        lines.extend([
            f'{index}. {item.text}',
            f'   - {item.source.title}, page {item.source.page}',
            f'   - Evidence: “{item.quote}”',
            '',
        ])
    lines.extend(['', 'Verification checks quote presence and numeric consistency. Review the cited pages.'])
    return '\n'.join(lines) + '\n'


def pdf_report(title: str, answer: Answer) -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(595, 842), pageCompression=1)
    pdf.setTitle('ResearchMind report')
    text = pdf.beginText(48, 791)
    text.setFont('Helvetica', 10)
    for paragraph in markdown(title, answer).splitlines():
        for line in wrap(paragraph, 87) or ['']:
            if text.getY() < 48:
                pdf.drawText(text)
                pdf.showPage()
                text = pdf.beginText(48, 791)
                text.setFont('Helvetica', 10)
            text.textLine(line)
    pdf.drawText(text)
    pdf.save()
    return buffer.getvalue()


def bibtex_field(value: str) -> str:
    table = str.maketrans({
        '\\': r'\textbackslash{}', '{': r'\{', '}': r'\}', '%': r'\%',
        '&': r'\&', '_': r'\_', '#': r'\#', '$': r'\$',
    })
    return ' '.join(value.split()).translate(table)
