import { useEffect, useMemo, useState } from "react";
    import type { ReactNode } from "react";
import {
  Activity, AlertTriangle, ArrowUpRight, Bot, Camera, Check, CheckCircle2,
  ChevronDown, Circle, Clock3, Command, Cpu, Gauge, Layers3, Loader2,
  Maximize2, Play, RotateCcw, ShieldCheck, SlidersHorizontal, Sparkles,
  TerminalSquare, Wifi, WifiOff, XCircle
} from "lucide-react";

type Result = { step_id: string; status: string; success: boolean; message: string;
  object_color: string; destination_color: string; recovery_action?: string };
type Status = { state: string; message: string; success: boolean | null;
  completed_steps: number; total_steps: number; stopped_early: boolean;
  results: Result[]; instruction: string; report_path?: string; plan?: any };
const API = "http://127.0.0.1:8000/api";
const initial: Status = { state:"idle", message:"Simulation is ready", success:null,
  completed_steps:0, total_steps:0, stopped_early:false, results:[], instruction:"" };

const samples = [
  "Move the red cube to the blue container, then move the green cube to the red container.",
  "Move the yellow cube to the blue container."
];

function App() {
  const [status, setStatus] = useState<Status>(initial);
  const [instruction, setInstruction] = useState(samples[0]);
  const [apiOnline, setApiOnline] = useState(false);
  const [busy, setBusy] = useState(false);
  const [cameraTick, setCameraTick] = useState(Date.now());
  const [showLogs, setShowLogs] = useState(false);

  const running = status.state === "running" || status.state === "starting";
  const progress = status.total_steps ? Math.round(status.completed_steps/status.total_steps*100) : 0;
  const statusLabel = status.state === "completed" ? "Completed" :
    status.state === "failed" || status.state === "error" ? "Attention required" :
    running ? "Executing" : "Standby";

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const [health, res] = await Promise.all([fetch(`${API}/health`), fetch(`${API}/status`)]);
        if (!health.ok || !res.ok) throw new Error("API unavailable");
        const data = await res.json();
        if (active) { setApiOnline(true); setStatus(data); setCameraTick(Date.now()); }
      } catch { if (active) setApiOnline(false); }
    };
    poll();
    const id = window.setInterval(poll, 1200);
    return () => { active = false; window.clearInterval(id); };
  }, []);

  const steps = useMemo(() => {
    const colors = ["red","green","yellow","blue"];
    return colors.map((color, i) => ({
      color, label: `${color[0].toUpperCase()+color.slice(1)} cube`,
      state: status.results.find(r => r.object_color === color)?.status ?? "queued",
      index: i
    }));
  }, [status.results]);

  async function startRun() {
    if (!apiOnline || running || instruction.trim().length < 8) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/run`, { method:"POST",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify({instruction}) });
      const payload = await res.json();
      if (!res.ok) throw new Error(payload.detail || "Could not start simulation");
      setStatus(s => ({...s, state:"starting", message:"Starting simulation"}));
    } catch (e) { alert(e instanceof Error ? e.message : "Request failed"); }
    finally { setBusy(false); }
  }

  async function reset() {
    if (!apiOnline || running) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/reset`, {method:"POST"});
      const payload = await res.json();
      if (!res.ok) throw new Error(payload.detail || "Reset failed");
    } catch (e) { alert(e instanceof Error ? e.message : "Reset failed"); }
    finally { setBusy(false); }
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark"><Bot size={22}/></div>
        <div><div className="brand-name">SIMVLA<span> / CONTROL</span></div><div className="brand-sub">PHYSICAL AI LAB</div></div>
      </div>
      <div className="workspace-label">WORKSPACE</div>
      <nav>
        <a className="nav-item active"><Layers3 size={17}/> Overview <span className="nav-pill">LIVE</span></a>
        <a className="nav-item"><Activity size={17}/> Execution history</a>
        <a className="nav-item"><Camera size={17}/> Vision & perception</a>
        <a className="nav-item"><Gauge size={17}/> Evaluation</a>
      </nav>
      <div className="side-divider"/>
      <div className="workspace-label">SYSTEM</div>
      <div className="system-row"><span className={`status-dot ${apiOnline?"online":"offline"}`}/><span>Python bridge</span><b>{apiOnline?"ONLINE":"OFFLINE"}</b></div>
      <div className="system-row"><span className="status-dot online"/><span>Simulation engine</span><b>PYBULLET</b></div>
      <div className="system-row"><span className="status-dot online"/><span>Planner</span><b>PHASE 8</b></div>
      <div className="system-row"><span className="status-dot online"/><span>Verifier</span><b>PHASE 9</b></div>
      <div className="sidebar-bottom">
        <div className="avatar">SV</div><div className="user-copy"><strong>SimVLA Operator</strong><span>Local workstation</span></div>
        <SlidersHorizontal size={17} className="muted-icon"/>
      </div>
    </aside>

    <main className="main">
      <header className="topbar">
        <div className="breadcrumbs">Workspace <span>/</span> <strong>Overview</strong></div>
        <div className="top-actions">
          <div className="connection"><span className={`status-dot ${apiOnline?"online":"offline"}`}/>{apiOnline?"Connected":"Bridge offline"}</div>
          <div className="top-avatar">SV</div>
        </div>
      </header>

      <div className="content">
        <section className="page-heading">
          <div><div className="eyebrow"><Sparkles size={13}/> ROBOTICS OPERATIONS</div>
            <h1>Simulation overview</h1>
            <p>Command, observe and verify your Franka manipulation workflow.</p></div>
          <div className={`state-chip ${status.state}`}><span className="state-pulse"/>{statusLabel}</div>
        </section>

        <section className="metrics">
          <Metric icon={<Activity/>} label="Execution state" value={statusLabel} detail={status.message} />
          <Metric icon={<CheckCircle2/>} label="Verified steps" value={`${status.completed_steps}/${status.total_steps || 0}`} detail="Independent scene checkpoints"/>
          <Metric icon={<ShieldCheck/>} label="Verification" value={status.success===true?"Passed":status.success===false?"Review":"Armed"} detail="Phase 9 scene-state validation"/>
          <Metric icon={<Cpu/>} label="Runtime" value="PyBullet" detail="Franka Panda · local simulation"/>
        </section>

        <section className="workspace-grid">
          <div className="panel viewport-panel">
            <div className="panel-head">
              <div><div className="panel-title"><span className="live-indicator"/> SIMULATION VIEWPORT</div><div className="panel-sub">Synthetic RGB · PyBullet TinyRenderer</div></div>
              <div className="viewport-actions"><span className="mini-tag">1280 × 800</span><button className="icon-btn" title="Refresh camera" onClick={()=>setCameraTick(Date.now())}><RotateCcw size={15}/></button></div>
            </div>
            <div className="viewport">
              {status.success !== null ?
                <img src={`${API}/camera?t=${cameraTick}`} alt="Live PyBullet simulation camera" onError={e => (e.currentTarget.style.opacity="0")} /> :
                <div className="viewport-empty"><div className="empty-orbit"><Bot size={42}/></div><strong>Simulation viewport ready</strong><span>Launch a task to initialize the live camera stream.</span></div>}
              <div className="viewport-overlay"><span><span className="record-dot"/> SIM FEED</span><span>LOCAL · DIRECT RENDER</span></div>
            </div>
            <div className="viewport-foot"><span><Camera size={14}/> RGB camera</span><span><Wifi size={14}/> {apiOnline?"Stream bridge connected":"Waiting for bridge"}</span><span>PyBullet TinyRenderer</span></div>
          </div>

          <div className="panel command-panel">
            <div className="panel-head"><div><div className="panel-title"><Command size={15}/> TASK COMMAND</div><div className="panel-sub">Natural-language manipulation request</div></div><span className="mini-tag">PHASE 5–9</span></div>
            <label className="field-label" htmlFor="instruction">INSTRUCTION</label>
            <textarea id="instruction" value={instruction} onChange={e=>setInstruction(e.target.value)} disabled={running}
              placeholder="Describe the pick-and-place task..."/>
            <div className="sample-row"><span>QUICK COMMANDS</span><button onClick={()=>setInstruction(samples[0])}>Two-step demo</button><button onClick={()=>setInstruction(samples[1])}>Single move</button></div>
            <div className="command-actions">
              <button className="primary-btn" disabled={!apiOnline||running||busy} onClick={startRun}>
                {busy||running?<Loader2 size={16} className="spin"/>:<Play size={16} fill="currentColor"/>}
                {running?"Executing":"Run simulation"}
              </button>
              <button className="secondary-btn" disabled={!apiOnline||running||busy} onClick={reset}><RotateCcw size={15}/> Reset</button>
            </div>
            <div className="command-note"><ShieldCheck size={15}/> Execution includes preflight checks and independent post-action verification.</div>
            <div className="task-progress">
              <div className="progress-top"><span>WORKFLOW PROGRESS</span><strong>{progress}%</strong></div>
              <div className="progress-track"><div style={{width:`${progress}%`}}/></div>
              <div className="progress-caption"><span>{status.completed_steps} completed</span><span>{status.total_steps} planned</span></div>
            </div>
          </div>
        </section>

        <section className="lower-grid">
          <div className="panel steps-panel">
            <div className="panel-head"><div><div className="panel-title"><Activity size={15}/> EXECUTION PIPELINE</div><div className="panel-sub">Task-level state and verification</div></div><span className="mini-tag">SEQUENTIAL</span></div>
            <div className="pipeline">
              {["Plan & validate","Scene preflight","Pick and place","Verify final state"].map((label,i)=>{
                const done = status.success===true || (i===0 && status.total_steps>0) || (i===1 && status.completed_steps>0) || (i===2 && status.completed_steps>0);
                const active = running && !done;
                return <div className="pipeline-step" key={label}><div className={`pipeline-icon ${done?"done":active?"active":""}`}>{done?<Check size={14}/>:active?<Loader2 size={14} className="spin"/>:<Circle size={13}/>}</div><div><strong>{label}</strong><span>{done?"Checkpoint complete":active?"In progress":"Awaiting task"}</span></div><div className="pipeline-line"/></div>
              })}
            </div>
            <div className="results-list">
              <div className="results-title">TASK RESULTS</div>
              {status.results.length===0?<div className="no-results">No task results yet. Run a command to populate checkpoints.</div>:
                status.results.map((r,i)=><div className="result-row" key={r.step_id+i}>
                  <div className={`result-icon ${r.success?"ok":"bad"}`}>{r.success?<Check size={14}/>:<XCircle size={14}/>}</div>
                  <div className="result-copy"><strong>{r.object_color} cube <span>→</span> {r.destination_color} container</strong><small>{r.status.replace(/_/g," ")} · {r.message}</small></div>
                  <span className={`result-status ${r.success?"ok":"bad"}`}>{r.success?"VERIFIED":"FAILED"}</span>
                </div>)}
            </div>
          </div>

          <div className="panel system-panel">
            <div className="panel-head"><div><div className="panel-title"><SlidersHorizontal size={15}/> SYSTEM HEALTH</div><div className="panel-sub">Local runtime components</div></div><span className="mini-tag">LOCAL</span></div>
            <div className="health-list">
              <Health name="API bridge" value={apiOnline?"Operational":"Not connected"} ok={apiOnline}/>
              <Health name="Language planner" value="Phase 8 · dependency-aware" ok={true}/>
              <Health name="Manipulation controller" value="Vision-guided · Phase 4" ok={true}/>
              <Health name="Scene verifier" value="Phase 7 · independent check" ok={true}/>
              <Health name="Fault handling" value="Phase 9 · safe stop" ok={true}/>
            </div>
            <button className="log-toggle" onClick={()=>setShowLogs(v=>!v)}><TerminalSquare size={15}/> {showLogs?"Hide":"Show"} execution details <ChevronDown size={14}/></button>
            {showLogs&&<pre className="log-box">{JSON.stringify(status,null,2)}</pre>}
            {status.report_path&&<div className="report-path"><CheckCircle2 size={14}/> Report saved on local machine<br/><code>{status.report_path}</code></div>}
          </div>
        </section>
        <footer><span>SIMVLA CONTROL CENTER <b>·</b> PHASES 01—10</span><span>LOCAL SIMULATION · NOT HARDWARE CONTROL</span></footer>
      </div>
    </main>
  </div>;
}

function Metric({icon,label,value,detail}:{icon:ReactNode,label:string,value:string,detail:string}) {
  return <div className="panel metric-card"><div className="metric-icon">{icon}</div><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-detail">{detail}</div></div>;
}
function Health({name,value,ok}:{name:string,value:string,ok:boolean}) {
  return <div className="health-row"><span className={`status-dot ${ok?"online":"offline"}`}/><div><strong>{name}</strong><small>{value}</small></div><span className={`health-state ${ok?"good":"warn"}`}>{ok?"READY":"OFFLINE"}</span></div>;
}
export default App;
