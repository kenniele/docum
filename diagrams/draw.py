"""Статические чертежи для сайта и печати. Все координаты в системе шириной 1000."""
from pathlib import Path
from html import escape

OUT = Path(__file__).resolve().parents[1] / "docs" / "assets"
INK = "#15191f"
BLUE = "#002fa7"
LIGHT = "#f3f5fa"


class Drawing:
    def __init__(self, height, title):
        self.items = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" '
            f'viewBox="0 0 1000 {height}"><title>{title}</title>',
            '<defs><marker id="end" viewBox="0 0 10 10" refX="10" refY="5" '
            'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
            f'<path d="M0 0L10 5L0 10Z" fill="{BLUE}"/></marker></defs>',
            '<rect width="100%" height="100%" fill="white"/>',
        ]

    def box(self, x, y, w, h, color=LIGHT, stroke=INK):
        self.items.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
                          f'fill="{color}" stroke="{stroke}" stroke-width="2"/>')

    def label(self, x, y, value, size=23, bold=False, color=INK, align="middle"):
        weight = "bold" if bold else "normal"
        self.items.append(f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" '
                          f'font-size="{size}" font-weight="{weight}" text-anchor="{align}" '
                          f'fill="{color}">{escape(value)}</text>')

    def line(self, points, attr='marker-end="url(#end)"'):
        self.items.append(f'<path d="M{points}" fill="none" stroke="{BLUE}" '
                          f'stroke-width="2.5" {attr}/>')

    def save(self, name):
        (OUT / f"{name}.svg").write_text("\n".join(self.items + ["</svg>\n"]))


def components():
    d = Drawing(434, "Границы системы")
    for x, w, label, sub in [(6, 215, "Оператор", "среда test"),
                              (321, 358, "Сервис управления", "HTTP API · проверка прав"),
                              (779, 215, "PostgreSQL", "флаги и аудит")]:
        d.box(x, 8, w, 101)
        d.label(x + w/2, 49, label, 25, True)
        d.label(x + w/2, 83, sub)
    d.line("221 61H321")
    d.line("679 61H779", 'marker-start="url(#end)" marker-end="url(#end)"')
    d.label(271, 48, "PUT", 22, True, BLUE)
    d.label(729, 48, "SQL", 22, True, BLUE)
    for x, name, api in [(6, "Микросервис заказов", 403), (536, "Второй микросервис", 597)]:
        d.box(x, 235, 458, 189, "white")
        d.label(x + 229, 276, name, 25, True)
        for offset, label in [(18, "Обработчик"), (282, "SDK и кеш")]:
            d.box(x+offset, 304, 158, 85)
            d.label(x+offset+79, 354, label)
        d.line(f"{x+176} 346H{x+282}")
        d.label(x+229, 333, "Bool", 21, True, BLUE)
        d.line(f"{x+361} 304V289H{x+436}V178H{api}V109")
        d.label(x+199, 160, "GET снимка по HTTPS", 23, True, BLUE)
    d.save("components")


def sequence():
    d = Drawing(688, "Запись, запросы снимков и локальное чтение")
    for x, text in [(127, "Оператор"), (374, "API"), (621, "PostgreSQL"), (868, "SDK")]:
        d.box(x-117, 5, 234, 58, BLUE, BLUE)
        d.label(x, 43, text, 25, True, "white")
        d.line(f"{x} 63V674", 'stroke-dasharray="5 7" opacity=".5"')
    for y, a, b, text in [(113,127,374,"PUT · версия 6"), (168,374,621,"Флаг и аудит"),
                          (223,621,374,"COMMIT · 7"), (278,374,127,"200 · версия 7"),
                          (333,868,374,"GET при запуске, затем каждые 5 с"),
                          (388,374,868,"0 с · версия 7, true"),
                          (443,868,374,"Связь прервана, нет подтверждений"),
                          (660,374,868,"61 с · связь есть, версия 8, false")]:
        d.box((a+b)/2-221 if abs(a-b)>300 else (a+b)/2-113, y-34,
              442 if abs(a-b)>300 else 226, 31, "white", "white")
        d.line(f"{a} {y}H{b}")
        d.label((a+b)/2,y-10,text,22,True)
    for y, text in [(475,"59 с     true/snapshot/7     Новая форма из кеша"),
                    (546,"60 с     false/default/0       Срок истёк, действует резерв")]:
        d.box(26,y,927,54,LIGHT,BLUE)
        d.label(54,y+35,text,24,True,BLUE,"start")
    d.save("sequence")


def storage():
    d = Drawing(522, "Структура данных PostgreSQL")
    for x, y, title, rows in [
        (279,5,"environments",["PK   name   text","        version   bigint"]),
        (6,216,"flags",["PK, FK   environment   text","PK         key   text","              enabled   boolean"]),
        (552,216,"flag_audit",["PK, FK   environment   text","PK         version   bigint","              key   text",
                               "              previous   boolean (NULL)","              enabled   boolean",
                               "              operator_id   text","              changed_at   timestamptz"])]:
        d.box(x, y, 442, 59+34*len(rows))
        d.box(x, y, 442, 48, BLUE, BLUE)
        d.label(x+221,y+33,title,26,True,"white")
        for i,row in enumerate(rows):
            d.label(x+21,y+81+i*34,row.replace(" ", "\u00a0"),23,False,INK,"start")
    d.line("500 132V172H227V216", "")
    d.line("500 172H773V216", "")
    d.label(520,161,"1",23,True,BLUE)
    for x in (227,773):
        d.label(x+43,205,"0..N",22,True,BLUE)
    d.label(227,455,"Одна строка на ключ среды",22,True)
    d.label(227,490,"Полная история — в flag_audit",22)
    d.save("storage")


if __name__ == "__main__":
    components()
    sequence()
    storage()
