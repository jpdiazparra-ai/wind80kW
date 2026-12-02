"""Vector PDF Gantt from the exact rows selected in the technical dashboard."""
from io import BytesIO

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from timeline_scroll import COLORS, MONTHS


def _wrap(text, width, size=8, font='Helvetica'):
    lines, line = [], ''
    for word in str(text).split():
        candidate = (line + ' ' + word).strip()
        if stringWidth(candidate, font, size) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
            line = ''
        for character in word:
            if stringWidth(line + character, font, size) > width:
                lines.append(line.rstrip())
                line = ''
            if line or character != ' ':
                line += character
    return lines + [line.rstrip()] if line else lines or ['']


def milestone_finish_rows(tasks, mode):
    """Read explicit Hito packages before grouping or dropping incomplete dates."""
    if tasks is None or 'Paquete / línea' not in tasks:
        return []
    markers = tasks[tasks['Paquete / línea'].fillna('').astype(str).str.contains(
        r'\bhitos?\b', case=False, regex=True, na=False)].copy()
    if markers.empty:
        return []
    end = 'Fin base' if mode == 'Base' else 'Fin previsto actual'
    markers['_finish'] = pd.to_datetime(markers[end] if end in markers else markers['_end'], errors='coerce')
    fields = [field for field in ['Proyecto', 'Hito objetivo', 'Paquete / línea'] if field in markers]
    result = []
    for _, group in markers.groupby(fields, sort=False, dropna=False):
        first = group.iloc[0]
        result.append(dict(name=str(first['Paquete / línea']),
                           context=' · '.join(str(first[field]) for field in ['Proyecto', 'Hito objetivo']
                                             if field in first and pd.notna(first[field]) and str(first[field]).strip()),
                           finish=group['_finish'].max()))
    return result


def _detail_table_pages(detail, currency):
    """Keep every column on one A3 landscape sheet; paginate rows vertically."""
    specs = [
        ('Hito objetivo', 'Hito objetivo', 100), ('Sistema', 'Sistema', 90),
        ('Paquete / línea', 'Paquete / línea', 100), ('ID', 'ID', 36),
        ('Actividad / entregable', 'Actividad / entregable', 215),
        ('Estado por avance', 'Estado por avance', 72),
        ('Presupuesto vigente', f'Presupuesto vigente · {currency}', 91),
        ('_progress', 'Avance físico', 60),
        *[(name, name, 76.25) for name in ['Inicio base', 'Fin base', 'Fin previsto actual']],
        ('_delay', 'Desvío previsto (días)', 61),
    ]
    return _table_pages(detail, currency, specs)


def _table_pages(detail, currency, specs):
    available = landscape(A3)[0] - 60
    widths = [weight / sum(spec[2] for spec in specs) * available for _, _, weight in specs]
    headers = [_wrap(label, width - 12, 8, 'Helvetica-Bold') for (_, label, _), width in zip(specs, widths)]
    pages, current, used = [], [], 0
    if detail is None:
        return specs, widths, headers, pages
    for _, row in detail.iterrows():
        cells = []
        for (field, _, _), width in zip(specs, widths):
            value = row.get(field)
            if pd.isna(value):
                value = 'Sin informar'
            elif field in ['Inicio base', 'Fin base', 'Fin previsto actual', 'Fin real']:
                value = pd.Timestamp(value).strftime('%d-%m-%Y')
            elif field in ['Presupuesto vigente', 'Presupuesto referencia']:
                value = ('US$ ' if currency == 'USD' else '$ ') + f'{float(value):,.0f}'.replace(',', '.')
            elif field == '_progress':
                value = f'{float(value):.1f}%'.replace('.', ',')
            elif field == '_delay':
                value = f'{float(value):g}'
            cells.append(_wrap(value, width - 12, 8))
        # Long descriptions continue without clipping or shrinking the font.
        max_lines = max(len(cell) for cell in cells)
        for offset in range(0, max_lines, 45):
            chunk = [cell[offset:offset + 45] if offset < len(cell) else [] for cell in cells]
            size = max(34, 14 + 11 * max(len(cell) for cell in chunk))
            capacity = landscape(A3)[1] - 133 - (max(len(cell) for cell in headers) * 11 + 16) - 60
            if current and used + size > capacity:
                pages.append(current)
                current, used = [], 0
            current.append((row, chunk, size))
            used += size
    if current:
        pages.append(current)
    return specs, widths, headers, pages


def technical_deviation_rows(tasks):
    """One ranking definition shared by the filtered web view and PDF appendix."""
    return tasks.loc[tasks['_delay'].gt(0)].nlargest(10, '_delay').copy()


def _deviation_table_pages(tasks, currency):
    ranked = technical_deviation_rows(tasks)
    ranked['_rank'] = [f'{index:02d}' for index in range(1, len(ranked) + 1)]
    specs = [('_rank', '#', 32), ('ID', 'ID', 48),
             ('Actividad / entregable', 'Actividad / entregable', 300),
             ('Sistema', 'Sistema', 145), ('Estado por avance', 'Estado por avance', 100),
             ('Presupuesto referencia', f'Referencia · {currency}', 120),
             *[(name, name, 100) for name in ['Fin base', 'Fin previsto actual', 'Fin real']],
             ('_delay', 'Desvío previsto (días)', 85)]
    columns, widths, headers, pages = _table_pages(ranked, currency, specs)
    return ranked, columns, widths, headers, pages or [[]]


def build_technical_timeline_pdf(rows, level, mode, compare_base, selections, *, selected_count=None, milestone_tasks=None,
                                 detail=None, detail_currency='CLP', deviation_tasks=None):
    """Preserve row order, grouping, date mode and baseline without re-filtering."""
    if rows.empty:
        raise ValueError('No hay actividades calendarizadas para descargar.')
    buffer = BytesIO()
    pdf = Canvas(buffer, pagesize=landscape(A4))
    pdf.setTitle('Cronograma técnico · selección actual')
    width, height = landscape(A4)
    margin, label_width, date_width = 30, 265, 112
    chart_x, chart_right = margin + label_width + date_width, width - margin
    today = pd.Timestamp.now(tz='America/Santiago').normalize().tz_localize(None)
    baseline = mode == 'Previsión actual' and compare_base
    start, finish = min(rows['_start'].min(), today), max(rows['_end'].max(), today)
    if baseline and rows['_base_end'].notna().any():
        finish = max(finish, rows['_base_end'].max())
    padding = pd.Timedelta(days=max(8, (finish - start).days * .05))
    start, finish = start - padding, finish + padding

    def x(date):
        return chart_x + (date - start).total_seconds() / (finish - start).total_seconds() * (chart_right - chart_x)

    def text(left, top, value, size=8, color='#334155', bold=False):
        pdf.setFillColor(colors.HexColor(color))
        pdf.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
        pdf.drawString(left, top, str(value))

    scheduled = len(rows) if level == 'Actividades' else int(rows['Actividades'].sum())
    omitted = max(0, (selected_count if selected_count is not None else scheduled) - scheduled)
    milestones = milestone_finish_rows(milestone_tasks if milestone_tasks is not None else rows, mode)
    # Two editorial columns keep selected filters and milestone dates together.
    card_gap = 12
    filter_width = 246
    milestone_x = margin + filter_width + 18
    milestone_width = width - margin - milestone_x
    card_width = (milestone_width - card_gap) / 2
    cover_top = height - 205
    cover_capacity = cover_top - 61

    def paginate_bands(bands):
        result, current, used = [], [], 0
        for content, size in bands:
            if current and used + size > cover_capacity:
                result.append(current)
                current, used = [], 0
            current.append((content, size))
            used += size + 8
        return result + [current]

    cards = []
    for name, value in selections.items():
        lines = _wrap(value, filter_width - 24, 10, 'Helvetica-Bold')
        for offset in range(0, len(lines), 18):
            chunk = lines[offset:offset + 18]
            cards.append(((name + (' · continuación' if offset else ''), chunk), 25 + 12 * len(chunk)))
    filter_pages = paginate_bands(cards)
    milestone_cards = []
    for index, item in enumerate(milestones):
        names = _wrap(item['name'], card_width - 28, 11, 'Helvetica-Bold')
        context = _wrap(item['context'], card_width - 28, 8)
        for offset in range(0, max(len(names), len(context)), 8):
            name_lines = names[offset:offset + 8] or ['(continuación)']
            context_lines = context[offset:offset + 8]
            milestone_cards.append((index + 1, item, name_lines, context_lines))
    bands = []
    for index in range(0, len(milestone_cards), 2):
        pair = milestone_cards[index:index + 2]
        size = max(91, max(65 + len(item[2]) * 13 + len(item[3]) * 10 for item in pair))
        bands.append((pair, size))
    milestone_pages = paginate_bands(bands)
    cover_count = max(len(filter_pages), len(milestone_pages))
    prepared = []
    for _, row in rows.iterrows():
        label = _wrap(row['_label'], label_width - 18, 8, 'Helvetica-Bold')
        context = (str(row.get('Sistema', '')) + ' / ' + str(row.get('Paquete / línea', ''))
                   if level == 'Actividades' else f'{int(row["Actividades"])} actividades · {row["_state"]}')
        context = _wrap(context, label_width - 18, 7)
        # Split unusually long descriptions across rows rather than clipping them.
        label_chunks = [label[i:i + 20] for i in range(0, len(label), 20)]
        context_chunks = [context[i:i + 8] for i in range(0, len(context), 8)]
        for i in range(max(len(label_chunks), len(context_chunks))):
            names = label_chunks[i] if i < len(label_chunks) else ['(continuación)']
            context_part = context_chunks[i] if i < len(context_chunks) else []
            prepared.append((row, names, context_part, max(48, 14 + 10 * len(names) + 9 * len(context_part))))
    pages, current, used = [], [], 0
    body_top = height - 145
    for item in prepared:
        if current and used + item[3] > body_top - 46:
            pages.append(current)
            current, used = [], 0
        current.append(item)
        used += item[3]
    if current:
        pages.append(current)
    detail_specs, detail_widths, detail_headers, detail_pages = _detail_table_pages(detail, detail_currency)
    deviation_pages = []
    if deviation_tasks is not None:
        ranked, deviation_specs, deviation_widths, deviation_headers, deviation_pages = _deviation_table_pages(deviation_tasks, detail_currency)
    total, page_number = cover_count + len(detail_pages) + len(pages) + len(deviation_pages), 0

    def header(subtitle, title='Cronograma técnico', page_size=None):
        nonlocal page_number
        page_number += 1
        page_width, page_height = page_size or landscape(A4)
        pdf.setPageSize((page_width, page_height))
        pdf.setFillColor(colors.HexColor('#0F2435'))
        pdf.rect(0, page_height - 62, page_width, 62, fill=1, stroke=0)
        text(margin, page_height - 28, title, 19, '#FFFFFF', True)
        text(margin, page_height - 46, subtitle, 9, '#D3E5EC')
        text(margin, 23, f'Generado {pd.Timestamp.now(tz="America/Santiago"):%d-%m-%Y %H:%M} · Hora de Chile', 7, '#64748B')
        pdf.drawRightString(page_width - margin, 23, f'Página {page_number} de {total}')

    def render_table_pages(table_frame, table_specs, table_widths, table_headers, table_pages, ranking=False):
        table_width, table_height = landscape(A3)
        for index, page in enumerate(table_pages):
            activity_label = 'actividad seleccionada' if len(table_frame) == 1 else 'actividades seleccionadas'
            header(f'{len(table_frame)} {activity_label} · {mode} · Tabla {index + 1} de {len(table_pages)}',
                   title='Control de plazos · Top 10' if ranking else 'Detalle del cronograma', page_size=landscape(A3))
            budget_field = 'Presupuesto referencia' if ranking else 'Presupuesto vigente'
            budget = table_frame[budget_field].sum(min_count=1)
            budget_label = ('US$ ' if detail_currency == 'USD' else '$ ') + f'{budget:,.0f}'.replace(',', '.') if pd.notna(budget) else 'Sin informar'
            pdf.setFillColor(colors.HexColor('#EDF8F5'))
            pdf.roundRect(margin, table_height - 117, table_width - 2 * margin, 40, 7, fill=1, stroke=0)
            text(margin + 14, table_height - 94, ('REFERENCIA DEL RANKING' if ranking else 'PRESUPUESTO VIGENTE') + f' · {detail_currency}', 8, '#0F766E', True)
            text(margin + 14, table_height - 109, budget_label, 12, '#0F766E', True)
            delayed = int(table_frame['_delay'].gt(0).sum())
            delay_label = 'actividad con desvío previsto positivo' if delayed == 1 else 'actividades con desvío previsto positivo'
            summary = f'Mayor desvío previsto: +{table_frame["_delay"].max():g} días' if ranking and delayed else f'{delayed} {delay_label}'
            text(margin + 320, table_height - 101, summary, 10, '#B45309', True)
            text(margin + 690, table_height - 101, 'Filtros del cronograma · Orden de mayor a menor desvío' if ranking else 'Mismos filtros y orden del detalle en pantalla', 9, '#475569')
            head_height = max(len(cell) for cell in table_headers) * 11 + 16
            top = table_height - 133
            pdf.setFillColor(colors.HexColor('#16384A'))
            pdf.rect(margin, top - head_height, table_width - 2 * margin, head_height, fill=1, stroke=0)
            left = margin
            for labels, cell_width in zip(table_headers, table_widths):
                for line_number, line in enumerate(labels):
                    text(left + 6, top - 14 - line_number * 11, line, 8, '#FFFFFF', True)
                left += cell_width
            row_top = top - head_height
            if ranking and table_frame.empty:
                text(margin + 14, row_top - 30, 'No hay actividades con desvío previsto positivo para los filtros seleccionados.', 11, '#64748B')
            for row_index, (row, cells, row_height) in enumerate(page):
                left, bottom = margin, row_top - row_height
                for (field, _, _), cell_width, lines in zip(table_specs, table_widths, cells):
                    background, foreground, bold = ('#F4F7FA' if row_index % 2 == 0 else '#FFFFFF'), '#334155', False
                    if field == 'Estado por avance':
                        background, foreground, bold = '#F1F5F9', COLORS.get(str(row.get(field)), '#64748B'), True
                    elif field == '_delay' and pd.notna(row.get(field)) and row[field] > 0:
                        background, foreground, bold = '#FFF1F2', '#B91C1C', True
                    elif field in ['Presupuesto vigente', 'Presupuesto referencia']:
                        background, foreground, bold = '#EDF8F5', '#0F766E', True
                    pdf.setFillColor(colors.HexColor(background))
                    pdf.rect(left, bottom, cell_width, row_height, fill=1, stroke=0)
                    for line_number, line in enumerate(lines):
                        text(left + 6, row_top - 15 - line_number * 11, line, 8, foreground, bold)
                    pdf.setStrokeColor(colors.HexColor('#DCE5EC'))
                    pdf.setLineWidth(.35)
                    pdf.line(left, bottom, left + cell_width, bottom)
                    pdf.line(left + cell_width, bottom, left + cell_width, row_top)
                    left += cell_width
                row_top = bottom
            text(margin, 43, 'Desvío previsto = fin previsto actual menos fin base · Días calendario · Sin informar conserva los datos faltantes de la fuente.', 8, '#64748B')
            pdf.showPage()

    for cover_index in range(cover_count):
        header(f'Selección actual · {level} · {mode}')
        text(margin, height - 84, 'RESUMEN EJECUTIVO / RUTA DE HITOS', 9, '#0F766E', True)
        kpi_width = (width - 2 * margin - 2 * card_gap) / 3
        kpis = [
            ('ACTIVIDADES SELECCIONADAS', scheduled + omitted, 'Alcance de los filtros actuales', '#0F2435', '#F0F5F9'),
            ('CON FECHAS VÁLIDAS', scheduled, 'Actividades incluidas en el Gantt', '#0F766E', '#EDF8F5'),
            ('SIN FECHAS VÁLIDAS', omitted, 'Actividades fuera del gráfico', '#B45309', '#FFF7EB'),
        ]
        for index, (label, value, note, accent, background) in enumerate(kpis):
            left, bottom = margin + index * (kpi_width + card_gap), height - 168
            pdf.setFillColor(colors.HexColor(background))
            pdf.roundRect(left, bottom, kpi_width, 70, 8, fill=1, stroke=0)
            text(left + 14, bottom + 51, label, 8, accent, True)
            text(left + 14, bottom + 18, value, 29, accent, True)
            text(left + 62, bottom + 20, note, 8, '#64748B')
        text(margin, height - 191, '01 / FILTROS APLICADOS', 9, '#64748B', True)
        text(milestone_x, height - 191, f'02 / FECHAS DE FIN · {len(milestones)} HITOS', 9, '#0F766E', True)
        card_top = cover_top
        for (name, lines), card_height in filter_pages[cover_index] if cover_index < len(filter_pages) else []:
            pdf.setFillColor(colors.HexColor('#F4F7FA'))
            pdf.roundRect(margin, card_top - card_height, filter_width, card_height, 6, fill=1, stroke=0)
            text(margin + 12, card_top - 12, name.upper(), 7, '#64748B', True)
            for line_number, line in enumerate(lines):
                text(margin + 12, card_top - 27 - line_number * 12, line, 10, '#0F2435', True)
            card_top -= card_height + 8
        card_top = cover_top
        palette = ['#0F766E', '#0369A1', '#6D28D9', '#B45309', '#BE185D']
        for pair, card_height in milestone_pages[cover_index] if cover_index < len(milestone_pages) else []:
            for column, (number, item, names, context) in enumerate(pair):
                left, bottom = milestone_x + column * (card_width + card_gap), card_top - card_height
                accent = palette[(number - 1) % len(palette)]
                pdf.setFillColor(colors.HexColor('#F1F6F8'))
                pdf.roundRect(left, bottom, card_width, card_height, 8, fill=1, stroke=0)
                pdf.setFillColor(colors.HexColor(accent))
                pdf.roundRect(left, bottom + 8, 3, card_height - 16, 1.5, fill=1, stroke=0)
                text(left + 14, card_top - 16, f'HITO {number:02d} · ' + ('FIN BASE' if mode == 'Base' else 'FIN PREVISTO'), 8, accent, True)
                for line_number, line in enumerate(names):
                    text(left + 14, card_top - 34 - line_number * 13, line, 11, '#0F2435', True)
                date = item['finish'].strftime('%d-%m-%Y') if pd.notna(item['finish']) else 'Sin fecha informada'
                text(left + 14, bottom + 17 + len(context) * 10, date, 23 if pd.notna(item['finish']) else 13, accent, True)
                for line_number, line in enumerate(context):
                    text(left + 14, bottom + 12 + (len(context) - line_number - 1) * 10, line, 8, '#64748B')
            card_top -= card_height + 8
        if not milestones:
            text(milestone_x, card_top - 22, 'No hay paquetes o líneas con la palabra Hito en la selección.', 10, '#64748B')
        text(margin, 46, 'Fin de hito: última fecha de fin de sus marcadores seleccionados en Paquete / línea. Respeta el modo de fechas.', 7, '#64748B')
        pdf.showPage()
        if cover_index == 0:
            render_table_pages(detail, detail_specs, detail_widths, detail_headers, detail_pages)

    for page in pages:
        header(f'{level} · {mode} · {scheduled} actividades con fechas · filtros en las páginas iniciales')
        y = height - 83
        for index, (state, color) in enumerate(COLORS.items()):
            pdf.setFillColor(colors.HexColor(color))
            pdf.circle(margin + index * 92 + 3, y + 2, 3, fill=1, stroke=0)
            text(margin + index * 92 + 11, y, state, 7)
        text(margin + 380, y, 'Rombo: actividad de un día · Línea celeste: hoy', 7)
        text(margin, y - 15, 'Barras: estado · Porcentaje: avance físico' + (' · Línea punteada: fin base' if baseline else ''), 7)
        top, row_top = body_top, body_top
        bottom = top - sum(item[3] for item in page)
        pdf.setFillColor(colors.HexColor('#EAF1F5'))
        pdf.rect(margin, top, width - 2 * margin, 25, fill=1, stroke=0)
        text(margin + 8, top + 9, 'ACTIVIDAD / GRUPO', bold=True)
        text(margin + label_width + 5, top + 9, 'INICIO / FIN', bold=True)
        ticks = [tick for tick in pd.date_range(start.to_period('M').to_timestamp(), finish, freq='MS') if tick >= start]
        stride = max(1, (len(ticks) + 5) // 6)
        for i, tick in enumerate(ticks):
            if i % stride == 0:
                value = f'{MONTHS[tick.month-1]} {tick.year}'
                text(min(x(tick) + 2, chart_right - stringWidth(value, 'Helvetica', 7)), top + 9, value, 7)
        for index, (row, label, context, row_height) in enumerate(page):
            row_bottom = row_top - row_height
            pdf.setFillColor(colors.HexColor('#F4F7FA' if index % 2 == 0 else '#FFFFFF'))
            pdf.rect(margin, row_bottom, width - 2 * margin, row_height, fill=1, stroke=0)
            pdf.setStrokeColor(colors.HexColor('#DFE7EE'))
            pdf.setLineWidth(.4)
            pdf.line(margin, row_bottom, chart_right, row_bottom)
            for tick in ticks:
                pdf.line(x(tick), row_bottom, x(tick), row_top)
            label_y = row_top - 13
            for line in label:
                text(margin + 8, label_y, line, 8, '#0F2435', True)
                label_y -= 10
            for line in context:
                text(margin + 8, label_y - 2, line, 7, '#64748B')
                label_y -= 9
            date_x = margin + label_width + 5
            text(date_x, row_top - 16, row['_start'].strftime('%d-%m-%Y'))
            text(date_x, row_top - 29, row['_end'].strftime('%d-%m-%Y'), bold=True)
            if baseline and pd.notna(row['_base_end']):
                text(date_x, row_top - 40, 'Base ' + row['_base_end'].strftime('%d-%m-%Y'), 7, '#64748B')
            left, right, middle = x(row['_start']), x(row['_end']), (row_top + row_bottom) / 2
            pdf.setStrokeColor(colors.HexColor('#0891B2'))
            pdf.setDash(3, 3)
            pdf.line(x(today), row_bottom, x(today), row_top)
            if baseline and pd.notna(row['_base_end']):
                pdf.setStrokeColor(colors.HexColor('#475569'))
                pdf.setDash(2, 2)
                pdf.line(left, middle - 10, x(row['_base_end']), middle - 10)
            pdf.setDash()
            pdf.setFillColor(colors.HexColor(COLORS.get(row['_state'], '#64748B')))
            if row['_start'] == row['_end']:
                path = pdf.beginPath()
                path.moveTo(left, middle + 5)
                for point in [(left + 5, middle), (left, middle - 5), (left - 5, middle)]:
                    path.lineTo(*point)
                path.close()
                pdf.drawPath(path, fill=1, stroke=0)
            else:
                pdf.roundRect(left, middle - 5, max(2, right - left), 10, 3, fill=1, stroke=0)
            progress = row.get('_progress')
            value = 'Sin avance' if pd.isna(progress) else f'{progress:.0f}%'
            text(min(right + 7, chart_right - stringWidth(value, 'Helvetica', 7) - 2), middle + 8, value, 7, '#0F2435')
            row_top = row_bottom
        pdf.setStrokeColor(colors.HexColor('#CBD5E1'))
        for boundary in [margin + label_width, chart_x]:
            pdf.line(boundary, bottom, boundary, top + 25)
        pdf.showPage()
    if deviation_pages:
        render_table_pages(ranked, deviation_specs, deviation_widths, deviation_headers, deviation_pages, ranking=True)
    pdf.save()
    return buffer.getvalue()
