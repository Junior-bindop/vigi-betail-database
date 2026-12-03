from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "docs" / "rapport"
PRESENTATION_DIR = ROOT / "docs" / "presentation"


def escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def make_pdf(path: Path) -> None:
    lines = [
        "VigiBetail - Rapport du membre 1",
        "Projet IFT533 - P03",
        "",
        "Responsabilite : MongoDB, Docker, API FastAPI, indexation et analyse",
        "",
        "Introduction",
        "VigiBetail vise a assurer la traçabilite sanitaire des animaux.",
        "Le membre 1 est responsable de MongoDB, du cluster distribue,",
        "de l'API et des preuves de disponibilite et de performance.",
        "",
        "Modele MongoDB",
        "Collections : animaux, eleveurs, marches, mouvements et outbox.",
        "Les identifiants fonctionnels permettent la relation avec Neo4j.",
        "",
        "Architecture Docker",
        "Trois conteneurs MongoDB 8 composent le replica set rs0.",
        "Ports locaux : 27017, 27018 et 27019 avec volumes persistants.",
        "",
        "API FastAPI",
        "GET /animaux/{id} et POST /mouvements.",
        "Idempotency-Key combinee a $setOnInsert et a une cle unique.",
        "",
        "Interface web",
        "Interface servie par FastAPI sur /app/.",
        "Elle donne acces aux requetes fonctionnelles Q1 a Q8.",
        "",
        "Experience de panne E4",
        "Le 3 decembre 2026, mongo2 secondaire a ete arrete.",
        "Pendant la panne, mongo1 est reste PRIMARY et mongo3 SECONDARY.",
        "Apres redemarrage, les trois membres etaient sains apres 10 secondes.",
        "GET /animaux/A000001 a repondu apres le retablissement.",
        "La continuite exacte de l'API pendant la panne n'a pas ete mesuree.",
        "",
        "Index E8",
        "Recherche E0001 : 18 resultats avant et apres index.",
        "Documents examines : 100000 avant, 18 apres; cles : 0 puis 18.",
        "Temps observe : 2055 ms avant, 5 ms apres (une execution).",
        "",
        "Aggregation E6",
        "scripts/mongo_analytics.js groupe les animaux par eleveur_id.",
        "",
        "Conclusion",
        "Le code MongoDB, Docker, FastAPI, les scripts et l'interface sont disponibles.",
        "E4 et E8 ont ete executes sur le cluster et le jeu de donnees final.",
    ]

    commands = []
    y = 760
    commands.append("BT /F1 18 Tf 50 770 Td")
    commands.append("(VigiBetail - Rapport du membre 1) Tj")
    commands.append("ET")
    y = 740
    commands.append("BT /F1 10 Tf 50 740 Td 16 TL")
    for index, line in enumerate(lines[1:], start=1):
        if index == 1:
            continue
        safe = escape_pdf(line)
        commands.append(f"({safe}) Tj")
        y -= 16
        commands.append(f"T*")
    commands.append("ET")

    stream = "\n".join(commands).encode("latin-1")
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1").decode("latin-1") + stream.decode("latin-1") + "\nendstream",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(obj.encode("latin-1"))
        pdf.extend(b"\nendobj\n")

    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(pdf)


def escape_pdf(text: str) -> str:
    replacements = {"\\": "\\\\", "(": "\\(", ")": "\\)", "é": "e", "ê": "e", "à": "a", "è": "e", "ç": "c", "ô": "o", "â": "a"}
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode("latin-1", "replace").decode("latin-1")


def ppt_slide(title: str, body: str, slide_number: int) -> str:
    runs = "".join(
        f'<a:r><a:rPr lang="fr-FR"/><a:t>{escape_xml(line)}</a:t></a:r><a:br/>'
        for line in body.splitlines()
    )
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>
<p:sp><p:nvSpPr><p:cNvPr id="2" name="Titre"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="fr-FR" sz="2800" b="1"/><a:t>{escape_xml(title)}</a:t></a:r></a:p></p:txBody><p:spPr/></p:sp>
<p:sp><p:nvSpPr><p:cNvPr id="3" name="Contenu"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p>{runs}</a:p></p:txBody><p:spPr/></p:sp>
</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"""


def make_pptx(path: Path) -> None:
    slides = [
        ("VigiBetail - Projet P03", "IFT533 - MongoDB + Neo4j\nResponsabilite du membre 1"),
        ("Architecture globale", "Docker Compose\nMongoDB 3 noeuds + Neo4j\nAPI FastAPI\nWorker Outbox"),
        ("Modele MongoDB", "animaux\neleveurs\noutbox\nIdentifiants fonctionnels communs"),
        ("Cluster a trois noeuds", "mongo1 : 27017\nmongo2 : 27018\nmongo3 : 27019\nReplica set rs0"),
        ("API FastAPI", "GET /animaux/{id}\nPOST /mouvements\nIdempotency-Key\nSetOnInsert avec cle unique"),
        ("Interface web", "Interface servie sur /app/\nRequêtes fonctionnelles Q1 à Q8\nConsultation et déclaration de mouvements"),
        ("Experience de panne E4", "mongo2 secondaire arrete\nmongo1 reste PRIMARY\nApres redemarrage : 3 membres sains\nGET API reussi apres retablissement"),
        ("Index MongoDB E8", "nReturned : 18 avant/apres\nDocuments examines : 100000 -> 18\nCles examinees : 0 -> 18\nTemps observe : 2055 ms -> 5 ms"),
        ("Aggregation E6 et conclusion", "Compter les animaux par eleveur\nMongoDB : persistance et analyse\nE4 et E8 mesures sur le cluster"),
    ]

    content_types = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>']
    content_types += [f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' for i in range(1, len(slides) + 1)]
    content_types.append("</Types>")

    rel_root = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/></Relationships>'
    sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i}"/>' for i in range(1, len(slides) + 1))
    presentation = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldIdLst>{sld_ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000" type="screen16x9"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
    presentation_rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>' for i in range(1, len(slides) + 1)) + "</Relationships>"
    slide_rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'

    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "".join(content_types))
        archive.writestr("_rels/.rels", rel_root)
        archive.writestr("ppt/presentation.xml", presentation)
        archive.writestr("ppt/_rels/presentation.xml.rels", presentation_rels)
        for index, (title, body) in enumerate(slides, start=1):
            archive.writestr(f"ppt/slides/slide{index}.xml", ppt_slide(title, body, index))
            archive.writestr(f"ppt/slides/_rels/slide{index}.xml.rels", slide_rels)


REPORT_DIR.mkdir(parents=True, exist_ok=True)
PRESENTATION_DIR.mkdir(parents=True, exist_ok=True)
make_pdf(REPORT_DIR / "rapport_membre1.pdf")
make_pptx(PRESENTATION_DIR / "presentation_membre1.pptx")
print(REPORT_DIR / "rapport_membre1.pdf")
print(PRESENTATION_DIR / "presentation_membre1.pptx")
