"""Resolve recreated Google Sheets tabs by name, preserving source separation."""
import unittest
from unittest.mock import Mock, patch

from analysis_option import SOURCE, load_workbook, published_sheet_ids, resolve_published_sheets
from tests.test_workbook_cost_gaps import source_frames


def manifest(names):
    return ''.join('items.push({name: "'+name+'", pageUrl: "sheet?gid='+gid+'", gid: "'+gid+'", initialSheet: false});' for name,gid in names)


class PublishedSheetTests(unittest.TestCase):
    def test_published_names_use_actual_gid_and_support_google_string_escapes(self):
        document=manifest([('Resumen','90'),('Plan','12'),('Revisi\\u00f3n','34'),('Costos','56')])
        self.assertEqual(published_sheet_ids(document),{'resumen':'90','plan':'12','revision':'34','costos':'56'})
        self.assertEqual(published_sheet_ids(manifest([('CAPEX\\x20origen','78')])),{'capex origen':'78'})
        with self.assertRaisesRegex(ValueError,'ambiguas'):
            published_sheet_ids(manifest([('Revision','1'),('Revisión','2')]))

    def test_complete_user_csv_url_is_normalized_and_missing_tabs_are_explicit(self):
        response=Mock(text=manifest([('Plan','123')]))
        with patch('analysis_option.requests.get',return_value=response) as get:
            base,sheets=resolve_published_sheets(SOURCE+'?output=csv&gid=old',( ('Plan','old'), ))
            self.assertEqual(base,SOURCE)
            self.assertEqual(sheets,(('Plan','123'),))
            self.assertEqual(get.call_args.args[0],SOURCE+'html')
            with self.assertRaisesRegex(ValueError,'Costos'):
                resolve_published_sheets(SOURCE,(('Plan','old'),('Costos','old2')))

    def test_loader_reads_current_tab_ids_instead_of_stale_configured_ids(self):
        frames=source_frames()
        # Include costs for all Plan IDs to avoid the independent source-revision retry.
        import pandas as pd
        frames['Costos']=pd.concat([frames['Costos'],frames['Costos'].iloc[5:6].copy(),frames['Costos'].iloc[5:6].copy()],ignore_index=True)
        frames['Costos'].iloc[6,0]='A664';frames['Costos'].iloc[7,0]='A665'
        actual={name:str(100+i) for i,name in enumerate(frames)}
        calls=[]
        def response(url,params=None,**kwargs):
            if url.endswith('pubhtml'):
                return Mock(text=manifest(actual.items()))
            calls.append(params['gid'])
            name=next(name for name,gid in actual.items() if gid==params['gid'])
            return Mock(content=frames[name].to_csv(index=False,header=False).encode('utf-8'))
        stale=tuple((name,'deleted-'+name) for name in frames)
        with patch('analysis_option.requests.get',side_effect=response):
            tasks,cash,_,_=load_workbook.__wrapped__(0,source_url=SOURCE+'?output=csv',sheets=stale)
        self.assertEqual(set(calls),set(actual.values()))
        self.assertEqual(len(tasks),3)
        self.assertEqual(set(cash['ID actividad']),{'A1','A664','A665'})


if __name__=='__main__':unittest.main()
