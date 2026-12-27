export async function register() {
  if (process.env.NEXT_RUNTIME !== 'nodejs') {
    return;
  }

  console.log('Loki instrumentation registered (nodejs)');
  const { worker } = await import('./lib/workflows/worker');
  const { getDB } = await import('./lib/db/sqlite');

  // Ensure DB is initialized on startup
  getDB();

  // Start scheduler loop every 60 seconds
  setInterval(async () => {
    try {
      const db = getDB();
      const scheduled = db.prepare(`
        SELECT * FROM workflow_schedules
        WHERE enabled = 1
      `).all() as Array<{ id: string; workflow_id: string }>;

      for (const schedule of scheduled) {
        void worker;
        void schedule;
      }
    } catch (err) {
      console.error('Scheduler loop error:', err);
    }
  }, 60000);
}
