"use client";

import { Bell, BellOff, Car, Check, Clock, Phone, Trash2, TriangleAlert, WifiOff, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import "./family.css";

type Plan = { id: number; what: string; who: string; status: string; reminders_sent: number };
type Entry = { ts: string; type: string; text: string };
type Reminder = { id: number; text: string; at: string; time: string };
type Report = { date: string; lines: string[] };
type FamilyState = {
	status: "ok" | "nudge" | "alert" | "in_call";
	headline: string;
	open_plans: Plan[];
	timeline: Entry[];
};

const STATUS_COPY: Record<FamilyState["status"], { kicker: string; title: string }> = {
	ok: { kicker: "Right now", title: "He is doing fine" },
	nudge: { kicker: "Needs a look", title: "He may have forgotten a plan" },
	alert: { kicker: "Needs help", title: "He asked for help" },
	in_call: { kicker: "On a call", title: "Family is talking with him" },
};

function PendantMark() {
	return (
		<svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true">
			<path d="M11 4.5c0 4 2.2 6.5 5 6.5s5-2.5 5-6.5" fill="none" stroke="#101418" strokeWidth="2.5" strokeLinecap="round" />
			<circle cx="16" cy="20" r="10" fill="#101418" />
			<circle cx="16" cy="20" r="3.2" fill="#f2f3f4" />
		</svg>
	);
}

function formatDate(d: string) {
	const t = new Date(`${d}T00:00:00`);
	if (Number.isNaN(t.getTime())) return d;
	return t.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
}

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
	const [report, setReport] = useState<Report | null>(null);
	const [reminders, setReminders] = useState<Reminder[]>([]);
	const [remText, setRemText] = useState("");
	const [remMode, setRemMode] = useState<"in" | "at">("in");
	const [remMinutes, setRemMinutes] = useState("10");
	const [remAt, setRemAt] = useState("");
	const [remMsg, setRemMsg] = useState("");

	const refreshExtras = useCallback(async () => {
		try {
			const [rep, rem] = await Promise.all([
				fetch("/api/family/report", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)),
				fetch("/api/family/reminders", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)),
			]);
			if (rep) setReport(rep);
			if (rem) setReminders(rem.reminders ?? []);
		} catch {
			// The main poll already shows the offline banner.
		}
	}, []);

	useEffect(() => {
		refreshExtras();
		const t = setInterval(refreshExtras, 5000);
		return () => clearInterval(t);
	}, [refreshExtras]);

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

	const addReminder = async (e: React.FormEvent) => {
		e.preventDefault();
		const body =
			remMode === "in"
				? { text: remText.trim(), in_minutes: Number(remMinutes) }
				: { text: remText.trim(), at: remAt };
		const ok = await post("/api/family/reminder", body);
		setRemMsg(ok ? "Reminder set" : "That did not save. Check the sentence and time.");
		if (ok) setRemText("");
		setTimeout(() => setRemMsg(""), 2500);
		refreshExtras();
	};
	const deleteReminder = async (id: number) => {
		await fetch(`/api/family/reminder/${id}`, { method: "DELETE" });
		refreshExtras();
	};

	if (!mounted) return <div className="dc" />;

	const status = state?.status ?? "ok";
	const copy = STATUS_COPY[status] ?? STATUS_COPY.ok;
	const lastEvent = state?.timeline[0];

	return (
		<div className="dc">
			<main className="dc-wrap">
				<header className="dc-top">
					<span className="dc-brand">
						<PendantMark />
						DemenClear
					</span>
					<span className={`dc-pill ${error ? "dc-pill--off" : "dc-pill--live"}`}>
						<i aria-hidden="true" />
						{error ? "Offline" : "Live"}
					</span>
				</header>

				{error && (
					<div className="dc-banner dc-banner--offline" role="status">
						<p>
							<WifiOff size={24} aria-hidden="true" />
							Cannot reach DemenClear. Trying again every second.
						</p>
					</div>
				)}

				{!monitoring && (
					<div className="dc-banner">
						<p>
							<BellOff size={24} aria-hidden="true" />
							The alarm is off on this phone. Tap once so it can ring if he asks for help.
						</p>
						<button type="button" className="dc-btn dc-btn--primary dc-btn--xl" onClick={startMonitoring}>
							<Bell aria-hidden="true" />
							Start monitoring
						</button>
					</div>
				)}

				<section className={`dc-status dc-status--${status}`} aria-live="polite">
					<span className="dc-status__kicker">
						{status === "ok" ? <Check size={22} aria-hidden="true" /> : status === "in_call" ? <Phone size={22} aria-hidden="true" /> : <TriangleAlert size={22} aria-hidden="true" />}
						{copy.kicker}
					</span>
					<h1 className="dc-status__title">{copy.title}</h1>
					<p className="dc-status__lead">{state?.headline ?? "Loading…"}</p>
				</section>

				<section className="dc-card">
					<h2 className="dc-card__title">Open plans</h2>
					<p className="dc-card__intro">Things someone told him to do later. He gets a reminder if he seems to forget.</p>
					{state?.open_plans.length ? (
						<ul className="dc-list">
							{state.open_plans.map((p) => (
								<li key={p.id} className="dc-plan">
									<div>
										<p className="dc-plan__what">{p.what}</p>
										<p className={`dc-plan__meta ${p.status === "forgotten" ? "dc-plan__meta--forgot" : ""}`}>
											<Clock size={18} aria-hidden="true" />
											{p.status === "forgotten"
												? "He may have forgotten"
												: p.reminders_sent
													? `Reminded ${p.reminders_sent} ${p.reminders_sent === 1 ? "time" : "times"}`
													: "Not reminded yet"}
										</p>
									</div>
									<button type="button" className="dc-btn dc-btn--outline dc-btn--large" onClick={() => done(p.id)}>
										<Check aria-hidden="true" />
										Done
									</button>
								</li>
							))}
						</ul>
					) : (
						<p className="dc-empty">No open plans right now.</p>
					)}
				</section>

				<section className="dc-card">
					<h2 className="dc-card__title">Reminders</h2>
					<p className="dc-card__intro">DemenClear says the sentence out loud at that time and shows it on the pendant.</p>
					<form onSubmit={addReminder}>
						<div className="dc-field">
							<label htmlFor="dc-rem-text">What to say</label>
							<input id="dc-rem-text" className="dc-input" value={remText} onChange={(e) => setRemText(e.target.value)} placeholder="Lunch is ready." autoComplete="off" />
						</div>
						<div className="dc-field">
							<label htmlFor="dc-rem-when">When</label>
							<div className="dc-when">
								<select id="dc-rem-when" className="dc-input dc-select" value={remMode} onChange={(e) => setRemMode(e.target.value as "in" | "at")}>
									<option value="in">In minutes</option>
									<option value="at">At a time</option>
								</select>
								{remMode === "in" ? (
									<input className="dc-input" type="number" min="0" inputMode="numeric" aria-label="Minutes from now" value={remMinutes} onChange={(e) => setRemMinutes(e.target.value)} />
								) : (
									<input className="dc-input" type="time" aria-label="Time" value={remAt} onChange={(e) => setRemAt(e.target.value)} />
								)}
							</div>
						</div>
						<div className="dc-form-foot">
							<button type="submit" className="dc-btn dc-btn--primary dc-btn--large" disabled={!remText.trim() || (remMode === "at" && !remAt)}>
								Set reminder
							</button>
							{remMsg && (
								<span role="status" className={`dc-saved ${remMsg === "Reminder set" ? "" : "dc-saved--bad"}`}>
									{remMsg}
								</span>
							)}
						</div>
					</form>
					{reminders.length ? (
						<ul className="dc-list">
							{reminders.map((r) => (
								<li key={r.id} className="dc-plan">
									<div>
										<p className="dc-plan__what">{r.text}</p>
										<p className="dc-plan__meta">
											<Clock size={18} aria-hidden="true" />
											{r.time}
										</p>
									</div>
									<button type="button" className="dc-btn dc-btn--outline dc-btn--large" onClick={() => deleteReminder(r.id)} aria-label={`Delete reminder: ${r.text}`}>
										<Trash2 aria-hidden="true" />
										Delete
									</button>
								</li>
							))}
						</ul>
					) : (
						<p className="dc-empty">No reminders waiting.</p>
					)}
				</section>

				<section className="dc-card">
					<h2 className="dc-card__title">Who is alerted</h2>
					<p className="dc-card__intro">The person DemenClear tells him it has called when he asks for help.</p>
					<form onSubmit={saveContact}>
						<div className="dc-field">
							<label htmlFor="dc-name">Name he knows them by</label>
							<input id="dc-name" className="dc-input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
						</div>
						<div className="dc-field">
							<label htmlFor="dc-relation">They are his</label>
							<input id="dc-relation" className="dc-input" value={relation} onChange={(e) => setRelation(e.target.value)} placeholder="granddaughter" autoComplete="off" />
						</div>
						{name.trim() && (
							<p className="dc-say">
								DemenClear will say: <strong>“I’ve told {name.trim()}. Stay where you are.”</strong>
							</p>
						)}
						<div className="dc-form-foot">
							<button type="submit" className="dc-btn dc-btn--primary dc-btn--large">
								Save
							</button>
							{saved && (
								<span role="status" className={`dc-saved ${saved === "Saved" ? "" : "dc-saved--bad"}`}>
									{saved === "Saved" ? "Saved" : "That did not save. Try again."}
								</span>
							)}
						</div>
					</form>
				</section>

				<section className="dc-card dc-report">
					<div className="dc-report__head">
						<h2 className="dc-card__title">Today’s report</h2>
						{report && <p className="dc-report__date">{formatDate(report.date)}</p>}
					</div>
					<p className="dc-card__intro">Counts and what happened. Text only, never recordings.</p>
					{report ? (
						<ul className="dc-report__lines">
							{report.lines.map((line) => {
								const m = line.match(/^(\d{1,2}:\d{2})\s+(.*)$/);
								const isAlertLine = /\balert\b/i.test(line);
								return (
									<li key={line} className={`dc-report__line ${isAlertLine ? "dc-report__line--alert" : ""}`}>
										{m ? <span className="dc-report__time">{m[1]}</span> : <span className="dc-report__dot" aria-hidden="true" />}
										<span>{(m ? m[2] : line).replace(/^alert:\s*/i, "Call for help: ")}</span>
									</li>
								);
							})}
						</ul>
					) : (
						<p className="dc-empty">The report is not ready yet. It appears once the server has today’s events.</p>
					)}
				</section>

				<section className="dc-card">
					<h2 className="dc-card__title">Today</h2>
					{state?.timeline.length ? (
						<ol className="dc-list">
							{state.timeline.map((e, i) => (
								<li key={`${e.ts}-${i}`} className={`dc-event ${e.type === "help" || e.type === "alert" ? "dc-event--help" : ""}`}>
									<span className="dc-event__time">{e.ts}</span>
									<p className="dc-event__text">{e.text}</p>
								</li>
							))}
						</ol>
					) : (
						<p className="dc-empty">Nothing has happened yet today.</p>
					)}
				</section>

				<p className="dc-foot">A prototype, not a medical device. Text only, never recordings.</p>
			</main>

			{isAlert && (
				<div className="dc-alert" role="alertdialog" aria-modal="true" aria-labelledby="dc-alert-title" aria-describedby="dc-alert-said">
					<div className="dc-alert__inner">
						<div className="dc-alert__icon">
							<Phone aria-hidden="true" />
						</div>
						<h2 id="dc-alert-title" className="dc-alert__title">
							He needs help
						</h2>
						<p id="dc-alert-said" className="dc-alert__said">
							{state?.headline}
						</p>
						{lastEvent && (
							<p className="dc-alert__last">
								<strong>{lastEvent.ts}</strong> {lastEvent.text}
							</p>
						)}
						<p className="dc-alert__note">He has been told to stay where he is.</p>
						<div className="dc-alert__actions">
							{!monitoring && (
								<button type="button" className="dc-btn dc-btn--onalert dc-btn--large" onClick={startMonitoring}>
									<Bell aria-hidden="true" />
									Turn on alarm sound
								</button>
							)}
							{/* biome-ignore lint/a11y/noAutofocus: the alert takes focus on its first answer */}
							<button type="button" autoFocus className="dc-btn dc-btn--white dc-btn--xl" onClick={() => ack("on_my_way")}>
								<Car aria-hidden="true" />
								I’m on my way
							</button>
							<button type="button" className="dc-btn dc-btn--onalert dc-btn--xl" onClick={() => ack("false_alarm")}>
								<X aria-hidden="true" />
								False alarm
							</button>
						</div>
					</div>
				</div>
			)}
		</div>
	);
}
