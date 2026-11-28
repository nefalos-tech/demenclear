"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type Plan = { id: number; what: string; who: string; status: string; reminders_sent: number };
type Entry = { ts: string; type: string; text: string };
type FamilyState = {
	status: "ok" | "nudge" | "alert" | "in_call";
	headline: string;
	open_plans: Plan[];
	timeline: Entry[];
};

const COLORS: Record<string, { bg: string; fg: string }> = {
	ok: { bg: "#1f7a3a", fg: "#ffffff" },
	nudge: { bg: "#f2a900", fg: "#1a1a1a" },
	alert: { bg: "#c62828", fg: "#ffffff" },
	in_call: { bg: "#1565c0", fg: "#ffffff" },
};

const page: React.CSSProperties = {
	minHeight: "100vh",
	background: "#f5f5f5",
	color: "#111",
	fontFamily: "system-ui, sans-serif",
	fontSize: 20,
	padding: 16,
	maxWidth: 520,
	margin: "0 auto",
};
const card: React.CSSProperties = {
	background: "#fff",
	borderRadius: 16,
	padding: 16,
	marginTop: 16,
	boxShadow: "0 1px 3px rgba(0,0,0,0.12)",
};
const bigButton: React.CSSProperties = {
	width: "100%",
	fontSize: 26,
	fontWeight: 700,
	padding: "20px 12px",
	borderRadius: 14,
	border: "none",
	marginTop: 12,
	cursor: "pointer",
};
const input: React.CSSProperties = {
	width: "100%",
	fontSize: 20,
	padding: 12,
	borderRadius: 10,
	border: "1px solid #bbb",
	background: "#fff",
	color: "#111",
	marginTop: 6,
	boxSizing: "border-box",
};

async function post(path: string, body: unknown) {
	const r = await fetch(path, {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(body),
	});
	return r.ok;
}

export default function FamilyPage() {
	const [state, setState] = useState<FamilyState | null>(null);
	const [error, setError] = useState(false);
	const [name, setName] = useState("");
	const [relation, setRelation] = useState("");
	const [saved, setSaved] = useState("");
	const [monitoring, setMonitoring] = useState(false);
	// Render only in the browser: the page depends on live server state and audio APIs.
	const [mounted, setMounted] = useState(false);
	useEffect(() => setMounted(true), []);
	const audio = useRef<AudioContext | null>(null);

	const refresh = useCallback(async () => {
		try {
			const r = await fetch("/api/family/state", { cache: "no-store" });
			if (!r.ok) throw new Error(String(r.status));
			setState(await r.json());
			setError(false);
		} catch {
			setError(true);
		}
	}, []);

	useEffect(() => {
		refresh();
		const t = setInterval(refresh, 1000);
		return () => clearInterval(t);
	}, [refresh]);

	useEffect(() => {
		fetch("/api/family/contact")
			.then((r) => r.json())
			.then((c) => {
				setName(c.name ?? "");
				setRelation(c.relation ?? "");
			})
			.catch(() => {});
	}, []);

	// Ring while an alert is open (needs one tap first: browsers block sound).
	const isAlert = state?.status === "alert";
	useEffect(() => {
		if (!isAlert || !monitoring) return;
		const ring = () => {
			const ctx = audio.current;
			if (ctx) {
				for (const offset of [0, 0.35]) {
					const osc = ctx.createOscillator();
					const gain = ctx.createGain();
					osc.frequency.value = 880;
					gain.gain.value = 0.3;
					osc.connect(gain).connect(ctx.destination);
					osc.start(ctx.currentTime + offset);
					osc.stop(ctx.currentTime + offset + 0.25);
				}
			}
			navigator.vibrate?.([400, 200, 400]);
		};
		ring();
		const t = setInterval(ring, 1500);
		return () => clearInterval(t);
	}, [isAlert, monitoring]);

	const startMonitoring = () => {
		audio.current = new AudioContext();
		audio.current.resume();
		setMonitoring(true);
	};

	const ack = async (action: "on_my_way" | "false_alarm") => {
		await post("/api/family/ack", { action });
		refresh();
	};
	const done = async (id: number) => {
		await post("/api/family/plan_done", { id });
		refresh();
	};
	const saveContact = async (e: React.FormEvent) => {
		e.preventDefault();
		const ok = await post("/api/family/contact", { name: name.trim(), relation: relation.trim() });
		setSaved(ok ? "Saved" : "Could not save");
		setTimeout(() => setSaved(""), 2000);
	};

	if (!mounted) return <main style={page} />;

	const status = state?.status ?? "ok";
	const color = COLORS[status] ?? COLORS.ok;

	return (
		<main style={page}>
			<h1 style={{ fontSize: 28, margin: "4px 0 0" }}>DemenClear family</h1>

			{!monitoring && (
				<button
					type="button"
					style={{ ...bigButton, background: "#222", color: "#fff" }}
					onClick={startMonitoring}
				>
					Start monitoring
				</button>
			)}

			<section
				style={{
					...card,
					background: color.bg,
					color: color.fg,
					minHeight: isAlert ? "45vh" : undefined,
				}}
			>
				<div style={{ fontSize: 18, textTransform: "uppercase", opacity: 0.9 }}>
					{error ? "Cannot reach server" : status === "ok" ? "All okay" : status === "nudge" ? "Check on him" : status === "alert" ? "Alert" : status}
				</div>
				<div style={{ fontSize: 32, fontWeight: 800, lineHeight: 1.2, marginTop: 8 }}>
					{state?.headline ?? "Loading..."}
				</div>
				{isAlert && state?.timeline[0] && (
					<div style={{ fontSize: 20, marginTop: 12 }}>
						{state.timeline[0].ts} {state.timeline[0].text}
					</div>
				)}
				{isAlert && (
					<>
						<button
							type="button"
							style={{ ...bigButton, background: "#fff", color: "#c62828" }}
							onClick={() => ack("on_my_way")}
						>
							On my way
						</button>
						<button
							type="button"
							style={{ ...bigButton, background: "rgba(0,0,0,0.25)", color: "#fff" }}
							onClick={() => ack("false_alarm")}
						>
							False alarm
						</button>
					</>
				)}
			</section>

			<section style={card}>
				<h2 style={{ fontSize: 24, margin: 0 }}>Open plans</h2>
				{state?.open_plans.length ? (
					state.open_plans.map((p) => (
						<div
							key={p.id}
							style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 12 }}
						>
							<div style={{ flex: 1 }}>
								<div style={{ fontWeight: 700 }}>{p.what}</div>
								<div style={{ fontSize: 16, color: "#555" }}>
									{p.status === "forgotten" ? "He may have forgotten" : `Reminded ${p.reminders_sent} times`}
								</div>
							</div>
							<button
								type="button"
								style={{ ...bigButton, width: "auto", marginTop: 0, fontSize: 20, padding: "12px 20px", background: "#1f7a3a", color: "#fff" }}
								onClick={() => done(p.id)}
							>
								Done
							</button>
						</div>
					))
				) : (
					<div style={{ marginTop: 8, color: "#555" }}>No open plans</div>
				)}
			</section>

			<section style={card}>
				<h2 style={{ fontSize: 24, margin: 0 }}>Contact who is alerted</h2>
				<form onSubmit={saveContact}>
					<label style={{ display: "block", marginTop: 12 }}>
						Name
						<input style={input} value={name} onChange={(e) => setName(e.target.value)} />
					</label>
					<label style={{ display: "block", marginTop: 12 }}>
						Relation
						<input style={input} value={relation} onChange={(e) => setRelation(e.target.value)} />
					</label>
					<button type="submit" style={{ ...bigButton, background: "#1565c0", color: "#fff", fontSize: 22 }}>
						Save contact {saved && `(${saved})`}
					</button>
				</form>
			</section>

			<section style={card}>
				<h2 style={{ fontSize: 24, margin: 0 }}>Timeline</h2>
				{state?.timeline.length ? (
					state.timeline.map((e, i) => (
						<div key={`${e.ts}-${i}`} style={{ marginTop: 10, display: "flex", gap: 12 }}>
							<span style={{ color: "#555", minWidth: 56 }}>{e.ts}</span>
							<span>{e.text}</span>
						</div>
					))
				) : (
					<div style={{ marginTop: 8, color: "#555" }}>Nothing yet</div>
				)}
			</section>
		</main>
	);
}
