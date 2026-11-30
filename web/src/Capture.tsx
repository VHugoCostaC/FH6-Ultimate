import { useEffect, useState } from "react";
import { captureApi, type CaptureStatus } from "./api";
import { num } from "./format";
import { ClassBadge } from "./Vehicles";

// "Measure in game" with FH6 Data Out. The app listens on 127.0.0.1; the game sends one packet per frame while driving.
// Saving stores the PI the game sent as MEASURED for this build's exact parts.

const DEFAULT_PORT = 5607;

export function Capture({ buildId, onSaved }: { buildId: number; onSaved: () => void }) {
  const [status, setStatus] = useState<CaptureStatus | null>(null);
  const [port, setPort] = useState(DEFAULT_PORT);
  const [confirm, setConfirm] = useState<string[]>([]);
  const [peaks, setPeaks] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    void captureApi.current().then(setStatus);
  }, []);
  const mine = status?.active && status.build_id === buildId;
  useEffect(() => {
    if (!mine) return;
    const t = setInterval(() => void captureApi.current().then(setStatus), 500);
    return () => clearInterval(t);
  }, [mine]);

  const start = async () => {
    try {
      setMsg(null);
      setConfirm([]);
      setStatus(await captureApi.start(buildId, port));
    } catch (e) {
      setMsg(String(e));
    }
  };
  const stop = async (save: boolean) => {
    try {
      await captureApi.stop(save, confirm, peaks);
      setStatus({ active: false });
      setMsg(save ? "Saved as measured." : "Capture cancelled.");
      if (save) onSaved();
    } catch (e) {
      setMsg(String(e));
    }
  };

  if (status?.active && !mine)
    return <p className="small">Another build's capture is running (build {status.build_id}). Stop it there first.</p>;

  if (!mine)
    return (
      <div className="capture">
        <p className="small">
          <b>Capture with Data Out.</b> In FH6: Settings → HUD and Gameplay → Data Out <b>On</b>, IP <code>127.0.0.1</code>,
          port <code>{port}</code>. Install exactly this build's parts in game, start the capture, then drive.
        </p>
        <div className="row">
          <label className="small">
            Port{" "}
            <input type="number" value={port} onChange={(e) => setPort(Number(e.target.value))} style={{ width: 80 }} />
          </label>
          <button className="primary" onClick={() => void start()}>
            Start capture
          </button>
        </div>
        {msg && <p className="small">{msg}</p>}
      </div>
    );

  const s = status;
  const needs = s.needs_confirmation ?? [];
  const confirmedAll = needs.every((n) => confirm.includes(n));
  return (
    <div className="capture live">
      <p className="small">
        Listening on 127.0.0.1:{s.port}. Packets {s.packets ?? 0}, while driving {s.driving_packets ?? 0}.
        {(s.packets ?? 0) > 0 && (s.driving_packets ?? 0) === 0 && " The game sends data only while you are driving."}
      </p>
      {s.car ? (
        <div className="cap-car">
          <ClassBadge code={s.car.class_code} pi={s.car.pi} />
          <span className="small">
            CarOrdinal {s.car.car_ordinal} · {s.car.drivetrain ?? "?"} · {s.car.num_cylinders} cyl
          </span>
        </div>
      ) : (
        <p className="muted">Waiting for packets while driving…</p>
      )}
      <ul className="checks">
        {(s.checks ?? []).map((c) => (
          <li key={c.check} className={c.ok ? "ok" : c.level === "block" ? "error" : "warning"}>
            {c.ok ? "✓" : "✗"} {c.check}: <span className="small">{c.detail}</span>
            {!c.ok && c.level === "confirm" && (
              <label className="small">
                {" "}
                <input
                  type="checkbox"
                  checked={confirm.includes(c.check)}
                  onChange={(e) =>
                    setConfirm(e.target.checked ? [...confirm, c.check] : confirm.filter((x) => x !== c.check))
                  }
                />{" "}
                I confirm the game shows this build
              </label>
            )}
          </li>
        ))}
      </ul>
      {s.peaks && s.peaks.power_kw !== null && (
        <p className="small">
          Highest seen: {num(s.peaks.power_kw, 1)} kW at {num(s.peaks.power_rpm)} rpm, {num(s.peaks.torque_nm, 1)} N·m at{" "}
          {num(s.peaks.torque_rpm)} rpm.{" "}
          <label>
            <input
              type="checkbox"
              checked={peaks}
              disabled={!s.peaks.full_throttle_seen}
              onChange={(e) => setPeaks(e.target.checked)}
            />{" "}
            I did a full-throttle pull to the redline: save these peaks too
          </label>
        </p>
      )}
      {s.layout && s.layout.some((l) => !l.ok) && (
        <p className="problem warning">
          Packet format check: {s.layout.filter((l) => !l.ok).map((l) => `${l.check} (${l.detail})`).join("; ")}. The
          parser may not match this game version; please report it.
        </p>
      )}
      <div className="row">
        <button className="primary" disabled={!s.can_save || !confirmedAll} onClick={() => void stop(true)}>
          Stop and save PI {s.car ? s.car.pi : ""}
        </button>
        <button onClick={() => void stop(false)}>Cancel</button>
      </div>
      {msg && <p className="problem error">{msg}</p>}
    </div>
  );
}
