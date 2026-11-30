import unittest
import zipfile
from test_core import BASE, FRU, case_dir
from core import discover, scan
import io
import shutil

class BatchTests(unittest.TestCase):
    def payload(self, serial, model):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            for name, value in (BASE | {'fruinfo.txt':FRU.replace('DEMO0000000000000001',serial).replace('PR210K',model)}).items():
                z.writestr('dump_info/' + name, value)
        return out.getvalue()

    def test_wrapper_keeps_hosts_separate_and_does_not_read_old_report(self):
        directory = case_dir()
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        batch = directory/'LogCollectResult.zip'
        with zipfile.ZipFile(batch,'w') as z:
            z.writestr('LogCollectResult/192.0.2.10/Datacollect_DEMO1_20261116150000.zip', self.payload('DEMO0000000000000001','PR210KPRO'))
            z.writestr(r'LogCollectResult\\192.0.2.11\\Datacollect_DEMO2_20261116150000.zip', self.payload('DEMO0000000000000002','PR210KI'))
            z.writestr('../../192.0.2.12/Datacollect_DEMO3_20261116150000.zip', b'corrupt')
            z.writestr('out/硬件巡检报告.html','ignore this')
            z.writestr('out/photos.zip',b'ignore this')
        self.assertEqual(discover(directory), [batch])
        self.assertEqual(discover(batch), [batch])
        result = scan([batch])
        self.assertEqual(result['packages'],3)
        self.assertEqual([(x['ip'],x['model']) for x in result['hosts']], [('192.0.2.10','PR210KPRO'),('192.0.2.11','PR210KI')])
        self.assertTrue(all(str(batch)+'!' in h['source'] for h in result['hosts']))
        self.assertEqual(len(result['errors']),1)
        self.assertIn('Datacollect_DEMO3',result['errors'][0]['source'])

    def test_device_package_with_nested_zip_is_not_treated_as_wrapper(self):
        directory = case_dir()
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        path=directory/'Datacollect_DEMO1_20261116150000.zip'
        path.write_bytes(self.payload('DEMO0000000000000001','PR210KPRO'))
        with zipfile.ZipFile(path,'a') as z:
            z.writestr('extras/Datacollect_DEMO2_20261116150000.zip',self.payload('DEMO0000000000000002','PR210KI'))
        result=scan([path])
        self.assertEqual((result['packages'],len(result['hosts']),result['errors']),(1,1,[]))
