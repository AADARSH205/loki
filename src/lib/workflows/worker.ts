import { agents, executeAgent } from './agents';

interface WorkflowStep {
  id: string;
  agent: string;
  input: string;
  output?: any;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'awaiting_approval';
  created_at: string;
  updated_at: string;
}

interface Workflow {
  id: string;
  name: string;
  steps: WorkflowStep[];
  status: 'pending' | 'running' | 'completed' | 'failed';
  approval_mode: 'ask_before_publish' | 'ask_every_step' | 'auto';
  created_at: string;
  updated_at: string;
}

export class WorkflowWorker {
  private workflows: Map<string, Workflow> = new Map();

  async plan(name: string, steps: Array<{ agent: string; input: string }>, approvalMode: string = 'ask_before_publish') {
    const id = `wf_${Date.now()}`;
    
    const workflow: Workflow = {
      id,
      name,
      steps: [],
      status: 'pending',
      approval_mode: approvalMode as any,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };

    // Create step IDs
    for (let i = 0; i < steps.length; i++) {
      const stepId = `step_${i}`;
      workflow.steps.push({
        id: stepId,
        agent: steps[i].agent,
        input: steps[i].input,
        output: undefined,
        status: 'pending',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      });
    }

    this.workflows.set(id, workflow);

    // Save to database
    const db = (await import('../db/sqlite')).getDB();
    db.prepare(`
      INSERT INTO workflows (id, name, steps, status, approval_mode, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?)
    `).run(
      id,
      name,
      JSON.stringify(workflow.steps),
      'pending',
      approvalMode,
      workflow.created_at,
      workflow.updated_at
    );

    return { id, workflow };
  }

  async executeStep(stepId: string) {
    const workflow = this.workflows.get(stepId);
    if (!workflow) return null;

    const stepIndex = workflow.steps.findIndex(s => s.id === stepId);
    if (stepIndex === -1) return null;

    const step = workflow.steps[stepIndex];

    // Update status
    step.status = 'running';
    step.updated_at = new Date().toISOString();
    workflow.updated_at = new Date().toISOString();

    // Execute agent
    const result = await executeAgent(step.agent, step.input);

    // Store result
    step.output = result;
    step.status = 'completed';

    // Check if we need to await approval
    if (workflow.approval_mode === 'ask_before_publish' && 
        ['publisher', 'image'].includes(step.agent)) {
      step.status = 'awaiting_approval';
    }

    return { step, result };
  }

  async approveWorkflow(workflowId: string) {
    const workflow = this.workflows.get(workflowId);
    if (!workflow) return null;

    // Continue to next step or mark completed
    const pendingSteps = workflow.steps.filter(s => 
      s.status === 'pending' || s.status === 'running' || s.status === 'awaiting_approval'
    );

    if (pendingSteps.length === 0) {
      workflow.status = 'completed';
      workflow.updated_at = new Date().toISOString();
      
      // Save to DB
      const db = (await import('../db/sqlite')).getDB();
      db.prepare(`
        UPDATE workflows SET status = ?, updated_at = ? WHERE id = ?
      `).run('completed', new Date().toISOString(), workflowId);
      
      return { workflow, completed: true };
    }

    // Resume next step
    const nextStep = pendingSteps[0];
    nextStep.status = 'running';
    
    return { workflow, resuming: nextStep.id };
  }

  async rejectWorkflow(workflowId: string) {
    const workflow = this.workflows.get(workflowId);
    if (!workflow) return null;

    // Reset all steps to pending
    workflow.steps.forEach(s => {
      s.status = 'pending';
      s.output = undefined;
    });
    
    workflow.status = 'pending';
    workflow.updated_at = new Date().toISOString();

    return { workflow, rejected: true };
  }

  getWorkflowStatus(workflowId: string) {
    return this.workflows.get(workflowId);
  }

  getWorkflows() {
    return Array.from(this.workflows.values());
  }

  async saveStep(step: WorkflowStep) {
    const db = (await import('../db/sqlite')).getDB();
    db.prepare(`
      INSERT INTO workflow_steps (id, workflow_id, step_order, agent, input, output, status, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET
        agent = excluded.agent,
        input = excluded.input,
        output = excluded.output,
        status = excluded.status,
        created_at = excluded.created_at,
        updated_at = excluded.updated_at
    `).run(
      step.id,
      step.id, // workflow_id simplified
      0, // step_order simplified
      step.agent,
      step.input,
      step.output ? JSON.stringify(step.output) : null,
      step.status,
      step.created_at,
      step.updated_at
    );
  }
}

export const worker = new WorkflowWorker();
export default worker;
