"""Durable watcher jobs: atomic claims, no blind replay after interrupted printing."""
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'Code')))
import watch_job_queue

class TestWatchJobQueue(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.temp.name, 'jobs.db')
        self.queue = watch_job_queue.WatchJobQueue(self.db)
    def tearDown(self):
        self.temp.cleanup()

    def test_duplicate_signature_and_fifo_persist(self):
        self.assertTrue(self.queue.enqueue('/line', '/line/a.txt', '4:100'))
        self.assertFalse(self.queue.enqueue('/line', '/line/a.txt', '4:100'))
        self.assertTrue(self.queue.enqueue('/line', '/line/a.txt', '5:101'))
        reopened = watch_job_queue.WatchJobQueue(self.db)
        a = reopened.claim(); b = reopened.claim()
        self.assertEqual((a['signature'], b['signature']), ('4:100', '5:101'))
        self.assertIsNone(reopened.claim())

    def test_interrupted_job_is_not_automatically_printed_twice(self):
        self.queue.enqueue('/line', '/line/a.txt', '4:100')
        job = self.queue.claim()
        reopened = watch_job_queue.WatchJobQueue(self.db)
        self.assertEqual(reopened.recover_interrupted(), 1)
        self.assertIsNone(reopened.claim())
        self.assertEqual(reopened.list_uncertain()[0]['id'], job['id'])
        self.assertTrue(reopened.resolve_uncertain(job['id'], retry=True))
        retried = reopened.claim()
        self.assertEqual(retried['id'], job['id'])
        self.assertNotEqual(retried['claim_token'], job['claim_token'])
        self.assertFalse(reopened.finish(job['id'], job['claim_token'], 'done'))
        self.assertTrue(reopened.finish(job['id'], retried['claim_token'], 'done'))

    def test_recovery_can_be_automatic_or_manual(self):
        self.queue.enqueue('/line', '/line/a.txt', 'one')
        old = self.queue.claim()
        self.assertEqual(self.queue.recover_interrupted('manual'), 1)
        self.assertEqual(self.queue.list_uncertain()[0]['id'], old['id'])
        self.assertIsNone(self.queue.claim())
        self.assertEqual(self.queue.recover_interrupted('auto'), 1)
        fresh = self.queue.claim()
        self.assertEqual(fresh['id'], old['id'])
        self.assertNotEqual(fresh['claim_token'], old['claim_token'])
        self.assertFalse(self.queue.finish(old['id'], old['claim_token'], 'done'))
        self.assertTrue(self.queue.finish(fresh['id'], fresh['claim_token'], 'done'))

    def test_invalid_recovery_policy_never_changes_jobs(self):
        self.queue.enqueue('/line', '/line/a.txt', 'one')
        job = self.queue.claim()
        with self.assertRaises(ValueError):
            self.queue.recover_interrupted('not-a-policy')
        self.assertTrue(self.queue.finish(job['id'], job['claim_token'], 'done'))

    def test_manual_resolution_and_completion(self):
        self.queue.enqueue('/line', '/line/a.txt', 'a')
        job = self.queue.claim()
        self.assertTrue(self.queue.finish(job['id'], job['claim_token'], 'done'))
        self.assertFalse(self.queue.finish(job['id'], job['claim_token'], 'done'))
        self.assertFalse(self.queue.resolve_uncertain(job['id'], retry=True))
        self.assertFalse(self.queue.enqueue('/line', '/line/a.txt', 'a'))
        with self.assertRaises(ValueError):
            self.queue.finish(job['id'], job['claim_token'], 'running')

    def test_claim_is_atomic_across_threads(self):
        self.queue.enqueue('/line', '/line/a.txt', 'a')
        barrier = threading.Barrier(2)
        results = []
        def worker():
            barrier.wait()
            results.append(watch_job_queue.WatchJobQueue(self.db).claim())
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(sum(result is not None for result in results), 1)

if __name__ == '__main__':
    unittest.main()
