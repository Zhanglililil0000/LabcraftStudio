"""Experiment inspector selection, validation and deferred writes."""
from .ui_language import ui_message, ui_text
from pathlib import Path

from PySide6.QtCore import Qt

from .browser import BIN
from .catalog import parse_meta


class ExperimentInfo:
    def collapse_empty_rate(self):
        if 'rate' in self.pending_meta or self.fields['rate'][1].text().strip():
            return
        if any(str(parse_meta(row['meta']).get('rate') or '').strip() for row in self.meta_rows):
            return
        self.field_actions['rate'][0].setChecked(False)
        self.toggle_field('rate',False)

    def polarization_options(self,kind):
        options={'SFG':['SSP','PPP','SPS','PSS','PSP','SPP','PPS','SSS'],
                 'Raman':['HV','VH','HH','VV'],'SHG':['PP','PS','SP','SS'],
                 'IR-AS':['P','S']}.get(kind,[])
        box,editor,_=self.fields['pol']
        value=editor.text()
        box.clear()
        box.addItems(['',*options])
        editor.setText(value)
        editor.setPlaceholderText('、'.join(options) or '自定义偏振')
        return options

    def change_kind(self,_):
        kind=self.fields['kind'][1].text().strip()
        self.queue_meta('kind')
        # Preserve existing and custom polarizations during batch edits.
        self.polarization_options(kind)
        self.show_polarization(kind=='SFG')
        if kind=='Raman':
            self.field_actions['excitation'][0].setChecked(True)
            self.form.setRowVisible(self.fields['excitation'][0],True)

    def show_polarization(self,sfg):
        filled=bool(self.fields['pol'][1].text().strip()) or any(
            parse_meta(r['meta']).get('pol') for r in self.meta_rows)
        action=self.field_actions['pol'][0]
        action.setChecked(sfg or filled)
        action.setEnabled(not (sfg or filled))
        self.form.setRowVisible(self.fields['pol'][0],sfg or filled)

    def toggle_field(self,key,visible):
        box,editor,_=self.fields[key]
        if not visible and (editor.text().strip() or key in self.pending_meta):
            self.field_actions[key][0].setChecked(True)
            return
        self.form.setRowVisible(box,visible)
        if visible: editor.setFocus()

    def queue_meta(self,key):
        if not self.meta_rows: return
        box,editor,_=self.fields[key]
        value=editor.text().strip()
        if key=='kind':
            index=box.findText(value)
            if index>=0: value=box.itemData(index)
        self.pending_meta[key]=value
        if key in self.field_actions:
            self.field_actions[key][0].setEnabled(False)
        self.meta_status.setText(ui_text('等待保存…'))
        self.meta_timer.start(450)

    def flush_meta(self):
        from datetime import date
        self.meta_timer.stop()
        if not self.pending_meta: return True
        changes=self.pending_meta.copy()
        self.meta_write_error=None
        if changes.get('date'):
            try:
                value=changes['date']
                if len(value)!=10 or date.fromisoformat(value).isoformat()!=value:
                    raise ValueError
            except ValueError:
                changes.pop('date')
        if changes:
            previous={r["id"]:r["meta"] for r in self.meta_rows}
            try:
                self.cat.update(self.meta_rows,changes)
            except Exception as exc:
                self.meta_write_error=exc
                self.meta_status.setText(ui_message(f'未保存：{exc}'))
                return False
            if any(previous[r['id']]!=r['meta'] for r in self.meta_rows):
                self.remember('实验信息',inverse=lambda:self.reverse_metadata(previous))
            for k,value in changes.items():
                self.pending_meta.pop(k)
                if k in self.field_actions:
                    self.field_actions[k][0].setEnabled(not value)
            if 'pol' in changes or 'kind' in changes:
                self.show_polarization(any(parse_meta(r['meta']).get('kind')=='SFG' for r in self.meta_rows))
            keys={r['id'] for r in self.meta_rows}
            for key in keys: self.search_cache.pop(key,None)
            if keys.intersection(l['id'] for l in self.layers) and changes.keys() & set(self.cfg.get('legend_fields',['pol','sample','concentration'])):
                self.draw()
        if self.pending_meta:
            self.meta_status.setText(ui_text('日期未保存，请填写 YYYY-MM-DD 或清空'))
            return False
        self.meta_status.setText(ui_message(f'已自动保存 · {len(self.meta_rows)} 项'))
        return True

    def finish_meta(self):
        if self.flush_meta(): return True
        if self.meta_write_error is not None or any(
                not self.cat.path(row).is_file() for row in self.meta_rows):
            from PySide6.QtWidgets import QMessageBox
            result=QMessageBox.warning(self,ui_text('实验信息'),self.meta_status.text()+
                '\n'+ui_text('放弃本次未保存的实验信息并继续？'),
                QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
            if result==QMessageBox.Discard:
                self.pending_meta.clear()
                return True
        self.statusBar().showMessage(ui_message(self.meta_status.text()),6000)
        self.restore({r['id'] for r in self.meta_rows})
        return False

    def selected(self):
        if not self.cat: return []
        return [self.cat.files[k] for item in self.tree.selectedItems()
                if (k:=item.data(0,Qt.UserRole)) in self.items and k in self.cat.files]

    def inspect(self):
        if not self.finish_meta(): return
        rows=self.selected()
        self.meta_rows=rows
        self.fits.refresh(rows)
        self.snr.refresh()
        node=self.tree.currentItem()
        deleted=node.data(0,BIN) if node and node.isSelected() else None
        recycled=self.recycled.get(deleted) if deleted and deleted!='bin' else None
        paths=[r['id'] for r in rows]
        metas=[parse_meta(r['meta']) for r in rows]
        if recycled and not rows:
            import os
            paths=[recycled]
            record=self.cat.db.execute('select meta from notes where path=?',(os.path.normcase(deleted),)).fetchone()
            if record: metas=[parse_meta(record[0])]
        name=Path(paths[0]).name if len(paths)==1 else f'已选 {len(paths)} 个文件' if paths else ui_text('请选择光谱')
        self.info.setProperty('userText',len(paths)==1)
        self.info.setText(ui_message(name) if len(paths)!=1 else name)
        self.info.setToolTip(chr(10).join(paths))
        self.meta_status.setText(ui_message('回收站 · 只读' if recycled else '修改将应用到全部选中项' if len(rows)>1 else ''))
        self.add_field.setEnabled(bool(rows))
        self.add_field.setToolTip(ui_text('显示或隐藏更多实验字段') if rows else ui_text('请先选择光谱文件后再添加字段'))
        for k,(box,editor,hint) in self.fields.items():
            values={str(m.get(k,'')) for m in metas}
            if k=='kind':
                value=next(iter(values)) if len(values)==1 else ''
                index=box.findData(value)
                box.setCurrentIndex(index)
                if index<0: editor.setText(value)
                self.polarization_options(editor.text())
            if k=='pol' and len(values)==1:
                hint=editor.placeholderText()
            editor.setPlaceholderText(ui_text('多个值' if len(values)>1 else hint))
            if k!='kind': editor.setText(next(iter(values)) if len(values)==1 else '')
            box.setEnabled(bool(rows))
            if k=='pol':
                self.show_polarization(any(m.get('kind')=='SFG' for m in metas))
            elif k in self.field_actions:
                action,title=self.field_actions[k]
                filled=any(v.strip() for v in values)
                show=filled or (k=='excitation' and self.fields['kind'][1].text()=='Raman')
                action.setChecked(show)
                action.setEnabled(not filled)
                self.form.setRowVisible(box,show)
