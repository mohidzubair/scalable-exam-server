const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, AlignmentType,
  HeadingLevel, WidthType, ShadingType, BorderStyle, LevelFormat, PageBreak, Footer, PageNumber,
  TableOfContents,
} = require("docx");

const RES = path.join(__dirname, "..", "results");
const D = JSON.parse(fs.readFileSync(path.join(RES, "report_data.json")));
const E = D.E;

// ---------- number helpers ----------
const fmt = (x, d = 1) => (x === null || x === undefined || Number.isNaN(x)) ? "n/a"
  : Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const val = (e, n, k) => { const v = E[e] && E[e][n] && E[e][n][k]; return v && typeof v === "object" && "mean" in v ? v.mean : null; };
const ci = (e, n, k) => { const v = E[e] && E[e][n] && E[e][n][k]; return v && typeof v === "object" && "ci" in v ? v.ci : null; };
const g = (e, n, k, d = 1) => fmt(val(e, n, k), d);
const gpm = (e, n, k, d = 1) => `${fmt(val(e, n, k), d)} ± ${fmt(ci(e, n, k), d)}`;

// ---------- layout helpers ----------
const FONT = "Calibri";
const W = 9638; // A4 text width in DXA with 2 cm margins
const children = [];
const P = (text, opts = {}) => children.push(new Paragraph({ children: runs(text), spacing: { after: 120, line: 276 }, ...opts }));
function runs(text) {
  // **bold** and `code` inside plain strings
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun(text.slice(last, m.index)));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true }));
    else out.push(new TextRun({ text: t.slice(1, -1), font: "Consolas", size: 20 }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun(text.slice(last)));
  return out;
}
const H1 = (t) => children.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] }));
const H2 = (t) => children.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] }));
const H3 = (t) => children.push(new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] }));
const B = (items, ref = "bullets") => items.forEach((t) => children.push(new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(t), spacing: { after: 60, line: 264 } })));
const N = (items) => { const ref = "num" + (numCount++); numRefs.push(ref); B(items, ref); };
let numCount = 0; const numRefs = [];
const pageBreak = () => children.push(new Paragraph({ children: [new PageBreak()] }));
let figNo = 0, tabNo = 0;
const caption = (t) => children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 }, children: [new TextRun({ text: t, italics: true, size: 19, color: "444444" })] }));
function img(file, widthIn, cap) {
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const wpx = widthIn * 96, hpx = wpx * h / w;
  children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 60 }, keepNext: true,
    children: [new ImageRun({ type: "png", data: buf, transformation: { width: wpx, height: hpx } })] }));
  figNo++; caption(`Figure ${figNo}: ${cap}`);
}
const border = { style: BorderStyle.SINGLE, size: 4, color: "B7C4CF" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(head, rows, widths, cap) {
  const total = widths.reduce((a, b) => a + b, 0);
  const ws = widths.map((x) => Math.round(x * W / total));
  ws[ws.length - 1] += W - ws.reduce((a, b) => a + b, 0);
  const cell = (t, i, isHead) => new TableCell({
    borders, width: { size: ws[i], type: WidthType.DXA },
    shading: isHead ? { fill: "DCE8F1", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: String(t).split("\n").map((line) => new Paragraph({ spacing: { after: 0 }, children: isHead ? [new TextRun({ text: line, bold: true, size: 19 })] : runs(line).map((r) => r) })),
  });
  if (cap) { tabNo++; children.push(new Paragraph({ keepNext: true, spacing: { before: 120, after: 60 }, children: [new TextRun({ text: `Table ${tabNo}: ${cap}`, bold: true, size: 19 })] })); }
  children.push(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: ws,
    rows: [new TableRow({ tableHeader: true, children: head.map((t, i) => cell(t, i, true)) }),
      ...rows.map((r) => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, i, false)) }))] }));
  children.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
}
const CH = path.join(RES, "charts");
const DG = __dirname;

// ======================= TITLE =======================
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600, after: 120 }, children: [new TextRun({ text: "Assignment 3", bold: true, size: 40 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: [new TextRun({ text: "Transport-Layer Design, Load Testing and Hardening of a Scalable Online-Exam Server", bold: true, size: 30, color: "1F4E79" })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 60 }, children: [new TextRun({ text: "Group Members", bold: true, size: 24 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 40 }, children: [new TextRun({ text: "Mohid Bin Zubair", size: 24 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 360 }, children: [new TextRun({ text: "Muhammad Hassan", size: 24 })] }));

P("**Summary.** We built an exam server in Python with two concurrency models (V1: one thread per connection, V3: asyncio event loop), a length-prefixed JSON protocol, session resume, idempotent SAVE/SUBMIT and durable storage in SQLite. We also built a load generator that copies real exam behaviour. We ran the experiments five times each at the full size of 2,000 clients. Main results:");
B([
  `**No acknowledged answer was ever lost.** Across all runs, including runs where we killed the server with SIGKILL in the middle of the exam, the checker found 0 lost and 0 wrong answers (about ${fmt(val("E5","disconnects_plus_crash","verify_acked_saves"),0)} acknowledged saves per crash run). Clients came back about ${g("E5","disconnects_plus_crash","recovery_s",1)} s after the restart.`,
  `**The deadline spike is easy for the server:** 2,000 SUBMITs in 5 s were all acknowledged; the slowest took ${g("E3","group_nodelay1","submit_max_ms",1)} ms (target: 10 s).`,
  `**Both server models handle 2,000 clients.** At 2,000 clients V3 used ${g("E1","async_2000","rss_peak_mb",0)} MB of memory and 3 threads, while V1 used ${g("E1","threaded_2000","rss_peak_mb",0)} MB and ${g("E1","threaded_2000","threads_peak",0)} threads. We recommend **V3**.`,
  `**Nagle's algorithm with a badly written client costs about 40 ms per request** (delayed ACK). Mean SAVE time went from about 1 ms to ${g("E3","group_split_nodelay0","save_mean_ms",0)} ms, so we turn on TCP_NODELAY.`,
  `**The biggest risk we found is the per-IP login rate limit for NAT labs.** When 1,000 lab students behind one IP log in within 1 s, the login p95 is ${fmt(val("E2","backlog4096_T1","login_p95_ms")/1000,1)} s because of our own limit, not TCP. We recommend a larger limit for known campus NAT addresses. A naive limit that also counts logged-in connections is far worse: only 300 of the 1,000 lab students could connect while the others stayed online.`,
]);
P("**Important note on scope.** All measurements in this report were taken on one Linux VM over the loopback interface. The server and the load generator ran on the same 2 vCPUs. Experiments that need network emulation (`tc netem`) or an attacker host (E6 and the SYN-flood part of E7) need the isolated Mininet/Docker lab. For these we give the exact procedure, the scripts and the expected values from our model, and we mark them clearly as **not yet measured**.");
pageBreak();
children.push(new Paragraph({ spacing: { after: 160 }, children: [new TextRun({ text: "Contents", bold: true, size: 30, color: "1F4E79" })] }));
["1. Problem Analysis and Stakeholder Requirements", "2. Background: Transport-Layer Mechanisms", "3. System and Protocol Design", "4. Implementation and Testing Approach", "5. Experimental Setup and Methodology", "6. Results and Analysis (E1-E8)", "7. Analytical Capacity Model vs Measurements", "8. Security Hardening and Its Side Effects", "9. Trade-offs and Recommended Configuration", "10. Ethical Considerations, Limitations and Lessons Learned", "11. References and Declaration of Tools and AI Assistance", "Individual Contribution Statement and Ethics Undertaking"].forEach((t) => children.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: t, size: 23 })] })));
pageBreak();

// ======================= 1. PROBLEM ANALYSIS =======================
H1("1. Problem Analysis and Stakeholder Requirements");
H2("1.1 The problem in simple words");
P("The university wants 2,000 students to take a timed exam online at the same time. Students connect from labs (many share one public IP through NAT), from hostels and from home, and some use weak mobile data. The server must cope with five hard moments:");
B([
  "**Start burst:** almost everyone logs in during the first minute.",
  "**Steady state:** every client auto-saves about every 30 s and sends a heartbeat.",
  "**Connection failures:** some students lose the network and come back, maybe many times. An answer that the server has acknowledged must never be lost.",
  "**Deadline spike:** most students press Submit in the last few seconds.",
  "**Overload or attack:** a SYN flood, slow clients that hold connections open, or buggy clients.",
]);
H2("1.2 Stakeholder-requirement matrix");
table(["Stakeholder", "What they need (requirement)", "Conflict with", "How we resolve it / priority"], [
  ["Students", "Log in fast (p95 < 2 s), never lose an answer, survive bad networks", "IT security (strict timeouts, per-IP limits)", "Long idle timeout (75 s) + RESUME; per-IP limits only before login. Priority 1 for no lost answers"],
  ["Invigilators / exam cell", "Correct timer, exam integrity, every SUBMIT recorded", "Students (durability adds latency)", "Server clock is the only clock; ACK only after commit. Latency cost measured at ~1 ms, so durability wins"],
  ["IT security", "Resist SYN floods, slow clients, abuse", "Students behind NAT", "SYN cookies, read timeout for half-sent messages, in-flight cap; NAT-aware limits"],
  ["Network administrators", "Do not saturate the campus uplink, share fairly", "Big buffers and many connections", "One persistent connection per student; small messages; paper download spread over the start minute"],
  ["University management", "Low cost, modest hardware", "Over-provisioning", "One 2-vCPU VM is enough (CPU < 40% at 15x the real request rate)"],
  ["Helpdesk", "Predictable behaviour, clear error messages", "Complex tuning", "Every rejection has a reason and retry_after_ms; per-second metrics file; few tuning knobs"],
], [1.3, 2.3, 1.6, 2.6], "Stakeholder-requirement matrix");
P("**Priority order when needs clash:** (1) no lost acknowledged answers, (2) every legitimate student can log in and submit, (3) protection against overload/attack, (4) latency, (5) cost. We chose this order because a lost answer or a locked-out lab is a much worse failure than a few hundred milliseconds of extra delay.");
H2("1.3 Functional requirements and where they are met");
table(["ID", "Requirement", "Our implementation"], [
  ["F1", "Protocol: LOGIN, GET_PAPER, SAVE, HEARTBEAT, SUBMIT, RESUME; ACK with seq and remaining time", "`protocol.py`, `session.py`. Every reply has `seq` and `remaining_ms` from the server clock"],
  ["F2", "Framing over a byte stream", "4-byte big-endian length + JSON body; partial reads handled; tested byte-by-byte"],
  ["F3", "Sessions and resume", "Random 128-bit token stored in SQLite; RESUME returns the list of saves the server holds"],
  ["F4", "Idempotency", "Primary key (student, seq): a repeated SAVE/SUBMIT returns ACK with `dup=true` and changes nothing"],
  ["F5", "Durability", "SQLite WAL + `synchronous=FULL`; ACK sent only after COMMIT; group commit"],
  ["F6", "Two concurrency models", "V1 `server_threaded.py`, V3 `server_async.py` (same logic in `session.py`)"],
  ["F7", "Timeouts and dead peers", "Pre-login 15 s, idle 75 s, half-message 10 s; TCP keep-alive 60 s + 3 x 10 s; heartbeat every 20 s"],
  ["F8", "Overload protection", "Max 4,000 connections, max 3,000 in-flight requests, per-IP pre-login and per-session limits, BUSY + retry_after_ms"],
  ["F9", "Observability", "`metrics.py` writes counters and p50/p99 per second as JSON lines"],
  ["F10", "Load generator", "`loadgen/loadgen.py`: burst, saves, heartbeats, disconnects, lost ACKs, slow clients, deadline spike, many source IPs"],
], [0.5, 2.5, 4], "Functional requirements");
H2("1.4 Non-functional targets (and changes we made)");
P("We kept the targets from the assignment. Because our test machine is small (2 vCPUs shared by server and load generator), we added one rule: a result counts as a pass only if it holds in all 5 repetitions. The fairness target (Jain's index ≥ 0.9) is measured on the mean SAVE time per client.");

// ======================= 2. BACKGROUND =======================
H1("2. Background: Transport-Layer Mechanisms");
P("This section explains the TCP features that matter for this system, in short and simple form.");
B([
  "**Three-way handshake and the two queues (RFC 9293).** When a SYN arrives, the kernel puts a half-open entry in the **SYN queue** (state SYN_RECV) and replies SYN-ACK. When the final ACK comes back, the connection moves to the **accept queue** until the program calls `accept()`. The accept queue size is `min(backlog, net.core.somaxconn)`. If it is full, Linux drops the ACK/SYN and counts `ListenOverflows` and `ListenDrops`.",
  "**SYN retransmission (RFC 6298).** If the SYN or SYN-ACK is lost, the client waits for its retransmission timeout. Linux starts at 1 s and doubles, so connection setup takes about 1 s, 3 s, 7 s, 15 s ... This is why a full queue makes logins jump to whole seconds.",
  "**SYN cookies (RFC 4987).** When the SYN queue is full, the server can encode the connection state in the sequence number instead of storing it. This keeps the server alive during a SYN flood, but some TCP options are lost.",
  "**TIME_WAIT.** The side that closes first keeps the socket in TIME_WAIT for 2·MSL. On Linux this is fixed at 60 s (`TCP_TIMEWAIT_LEN`). Many short connections create many TIME_WAIT sockets and can use up ephemeral ports.",
  "**Keep-alive (RFC 1122).** TCP can send empty probes on idle connections. Linux defaults are 7200 s idle, then 9 probes every 75 s, so a dead peer is found after about 2 hours 11 minutes unless we change them.",
  "**Nagle's algorithm and delayed ACK.** Nagle holds back a small segment while earlier data is unacknowledged. The receiver may delay its ACK (up to about 40 ms on Linux). Together they can add about 40 ms to a request that is sent in two small writes. `TCP_NODELAY` turns Nagle off.",
  "**Flow and congestion control (RFC 5681).** The receive window limits how much a slow receiver can be sent; the congestion window (cwnd) grows with slow start and is cut on loss. On lossy mobile links, losses cause retransmissions and RTO back-off.",
]);

// ======================= 3. DESIGN =======================
H1("3. System and Protocol Design");
H2("3.1 Architecture");
P("Figure 1 shows the parts of the system. Both servers share the same request logic, storage and limits. Only the way connections are handled is different.");
img(path.join(DG, "arch.png"), 2.3, "Architecture of the exam server");
H2("3.2 Message format and framing");
P("Each message is a **4-byte big-endian length** followed by a **UTF-8 JSON object**. We picked length-prefixing because TCP is a byte stream: one `recv()` can return half a message or two messages. The decoder keeps a buffer and only returns complete messages. Clients may send at most 64 KB per message; larger frames close the connection (protection against memory abuse).");
table(["Request", "Fields", "Reply (always has seq and remaining_ms)"], [
  ["LOGIN", "student", "ACK + token (or BUSY with retry_after_ms)"],
  ["RESUME", "token", "ACK + held_seqs (saves the server has) + submitted flag"],
  ["GET_PAPER", "-", "ACK + paper (40 questions, about 38 KB)"],
  ["SAVE", "seq, qid, answer", "ACK (dup=true if already stored); sent only after COMMIT"],
  ["HEARTBEAT", "-", "ACK (gives the client the server's remaining time)"],
  ["SUBMIT", "seq", "ACK after COMMIT; later SAVEs are refused"],
], [1.2, 1.6, 4.2], "Protocol messages");
H2("3.3 Message sequence and state diagram");
img(path.join(DG, "sequence.png"), 5.2, "Message sequence including a lost ACK and a RESUME");
img(path.join(DG, "state.png"), 6.3, "Connection/session state diagram");
H2("3.4 Key design decisions");
B([
  "**Sequence numbers make retries safe.** The client gives each SAVE a new `seq` and keeps the same `seq` when it retries. The `saves` table has primary key (student, seq), so a retry is stored once and gets `dup=true`. The `answers` table keeps only the answer with the highest seq per question, so a late retry cannot overwrite a newer answer.",
  "**ACK only after the data is on disk.** A single writer thread owns SQLite. Requests wait on a Future that completes only after `COMMIT` returns (with `synchronous=FULL` this includes fsync). So if the server crashes, everything it acknowledged is already on disk.",
  "**Group commit.** The writer takes every request waiting in its queue (up to 512) and commits them in one transaction. Under load, one fsync serves many students.",
  "**The server clock is the only clock.** Every reply carries `remaining_ms`, so a client with a wrong clock still shows the correct time.",
  "**Sessions live in the database,** so RESUME works even after a server restart.",
  "**The client closes first** at the end, so TIME_WAIT sockets are spread over 2,000 client machines instead of collecting on the server.",
]);

// ======================= 4. IMPLEMENTATION =======================
H1("4. Implementation and Testing Approach");
table(["Module", "Lines of responsibility"], [
  ["protocol.py", "Framing, encode/decode, partial-read decoder"],
  ["server_threaded.py (V1)", "Blocking accept loop, one thread per connection, 256 KB thread stacks"],
  ["server_async.py (V3)", "asyncio streams (epoll on Linux), one event loop thread"],
  ["session.py", "LOGIN/RESUME/SAVE/SUBMIT logic shared by both servers, token cache"],
  ["store.py", "SQLite WAL, writer thread, per-save or group commit, recovery after restart"],
  ["limits.py", "Global caps, per-IP pre-login pool, token buckets per IP (login) and per session (save)"],
  ["metrics.py", "Counters and latency percentiles every second (JSON lines)"],
  ["loadgen/loadgen.py", "Simulated students (see Section 5.2)"],
  ["verify.py", "Compares every ACK the clients saw with the database"],
  ["experiments/run.py", "Runs each experiment 5 times, samples /proc and kernel counters"],
  ["labnet/", "`tc` scripts for the path profiles, recommended `sysctl` values"],
  ["tests/test_core.py", "8 unit tests (all pass)"],
], [2.2, 4.8], "Code modules");
P("**Read timeouts.** Both servers wait for the first byte of a message with the idle timeout. Once the first byte arrives, the rest of the message must arrive within 10 s. This stops slow 'trickle' clients that send one byte at a time.");
P("**Testing.** The unit tests check: framing when data arrives one byte at a time, two messages in one read, oversized frames, duplicate SAVE and SUBMIT, an old seq not overwriting a newer one, data surviving a restart, and the NAT-aware limits. End-to-end correctness is checked after every experiment run by `verify.py`, which looks up every acknowledged SAVE and SUBMIT in the database.");

// ======================= 5. SETUP =======================
H1("5. Experimental Setup and Methodology");
H2("5.1 Test environment");
table(["Item", "Value"], [
  ["Hardware", "1 VM, 2 vCPU Intel Xeon @ 2.10 GHz, 8 GB RAM, ext4 on virtual disk"],
  ["OS / kernel", `Linux ${D.env.kernel}`],
  ["Runtime", "Python 3.13, SQLite (WAL, synchronous=FULL)"],
  ["Network", "Loopback interface (no emulated delay or loss); clients use many source IPs in 127.0.0.0/8"],
  ["Kernel settings", "somaxconn 4096, tcp_max_syn_backlog 512, tcp_syncookies 1, port range 32768-60999, tcp_fin_timeout 60, congestion control bbr (VM default)"],
  ["Limits", "ulimit -n 20000"],
  ["Repetitions", "5 per configuration (3 for E7), different random seeds; mean ± 95% confidence interval (t-distribution)"],
], [1.6, 5.4], "Test environment");
H2("5.2 Client behaviour model");
B([
  "**Arrival:** each client starts at a uniformly random time inside the arrival window (60 s, 10 s or 1 s). With 2,000 clients this is close to a Poisson process.",
  "**Groups / NAT:** 50% of clients share one source address (a lab behind NAT); every other client has its own address.",
  "**Think time:** SAVE every 30 s (± 10%) and HEARTBEAT every 20 s in the realistic runs. E1 uses an accelerated model (SAVE every 2 s, HEARTBEAT every 4 s) which is 15x the real request rate, to stress the server.",
  "**Message sizes:** answers are 20-400 characters; the paper is about 38 KB.",
  "**Disconnects:** with probability p per SAVE the client loses the link: half the time before sending (it must RESUME), half the time after sending (the server stored it but the ACK is lost). It stays offline 0.5-3 s.",
  "**Retries:** exponential backoff starting at 0.5 s, doubling up to 8 s, multiplied by a random factor 0.5-1.5 (jitter). The same seq is reused.",
  "**Deadline:** SUBMIT times are uniform over the last 5 s.",
]);
H2("5.3 How emulation differs from a real exam day");
B([
  "Loopback has no delay, loss or bandwidth limit, so network effects (mobile loss, slow downloads) are not in our measured numbers. They are covered by the model in Section 7 and by the lab plan for E6.",
  "The load generator ran on the same 2 vCPUs as the server, so measured latency includes the client's own CPU time and the server had less CPU than it would alone.",
  "Real students are less regular than our model, and a real lab NAT box also has its own connection table and timeouts.",
  "TIME_WAIT sockets from one run remain for 60 s and can be seen in the next run's counters (we explain this where it matters).",
]);

// ======================= 6. RESULTS =======================
H1("6. Results and Analysis");
H2("6.1 E1: Concurrency model comparison");
img(path.join(CH, "e1.png"), 6.5, "E1: SAVE p99, server CPU and memory vs number of clients (mean ± 95% CI, 5 runs, accelerated load)");
table(["Clients", "Model", "SAVE p50 (ms)", "SAVE p99 (ms)", "CPU (%)", "RSS (MB)", "Threads", "FDs", "Jain"],
  [100, 500, 1000, 2000].flatMap((n) => ["threaded", "async"].map((mo) => [String(n), mo === "threaded" ? "V1" : "V3",
    g("E1", `${mo}_${n}`, "save_p50_ms", 2), gpm("E1", `${mo}_${n}`, "save_p99_ms", 1), g("E1", `${mo}_${n}`, "cpu_pct", 1),
    g("E1", `${mo}_${n}`, "rss_peak_mb", 1), g("E1", `${mo}_${n}`, "threads_peak", 0), g("E1", `${mo}_${n}`, "fds_peak", 0), g("E1", `${mo}_${n}`, "jain_save", 2)])),
  [0.8, 0.7, 1, 1.3, 0.8, 0.9, 0.9, 0.8, 0.7], "E1 results (accelerated load: 0.75 requests/s per client)");
P(`**What we see.** Both models meet the latency target easily on this machine: SAVE p99 stays below ${fmt(Math.max(val("E1","threaded_2000","save_p99_ms"), val("E1","async_2000","save_p99_ms")) + 5, 0)} ms even at 2,000 clients, far below the 1 s target. The difference is in resources. V1 needs one thread per student, so memory grows by about ${fmt((val("E1","threaded_2000","rss_peak_mb")-val("E1","threaded_100","rss_peak_mb"))/1900*1024,0)} KB per client (${g("E1","threaded_2000","rss_peak_mb",0)} MB at 2,000), and each thread also reserves a 256 KB stack. V3 stays at 3 threads and ${g("E1","async_2000","rss_peak_mb",0)} MB. CPU use is similar (Python's GIL means V1 cannot use two cores for Python code either).`);
P(`**Where each model starts to degrade.** V1 degrades first: with 8 MB default stacks, 2,000 threads would reserve 16 GB of virtual memory, and the scheduler has to switch between thousands of threads; we had to lower the stack size to make it safe. Its p99 was also more variable (wider confidence interval). V3 is limited by one CPU core: from the measured service demand of about ${fmt(D.service_demand_ms,2)} ms of CPU per request, one core can serve about ${fmt(D.max_rate,0)} requests/s (see Section 7.3). The login p95 of about 0.44 s at 2,000 clients in both models is not caused by the server model. It comes from our per-IP login rate limit (1,000 NAT clients in 5 s = 200 logins/s, above the 100/s limit with a burst of 400). The ${g("E1","async_2000","busy",0)} BUSY replies prove this.`);
P(`**Fairness.** Jain's index on mean SAVE time per client was ${g("E1","async_100","jain_save",2)} at 100 clients and ${g("E1","async_2000","jain_save",2)} (V3) / ${g("E1","threaded_2000","jain_save",2)} (V1) at 2,000. Below 0.9 at full load is mostly caused by a few clients that happened to hit the login rate limit and the shared CPU with the load generator. With ~7 samples per client, the index is also noisy (see the confidence intervals in the data files).`);

H2("6.2 E2: Start-of-exam burst (listen backlog, accept queue, SYN queue)");
img(path.join(CH, "e2.png"), 5.8, "E2: login p95 for 2,000 logins with different backlog and arrival windows");
table(["Backlog", "Window", "Login p50 (ms)", "Login p95 (ms)", "Connects > 0.9 s", "ListenOverflows", "SYN retrans", "Failures"],
  [["4096", "60 s", "backlog4096_T60"], ["4096", "10 s", "backlog4096_T10"], ["128", "10 s", "backlog128_T10"], ["4096", "1 s", "backlog4096_T1"], ["128", "1 s", "backlog128_T1"], ["16", "1 s", "backlog16_T1"]]
    .map(([b, t, n]) => [b, t, g("E2", n, "login_p50_ms", 1), gpm("E2", n, "login_p95_ms", 0), g("E2", n, "connect_over_0_9s", 1), g("E2", n, "ListenOverflows", 1), g("E2", n, "TCPSynRetrans", 1), g("E2", n, "fail_rate_pct", 1) + "%"]),
  [0.8, 0.8, 1, 1.3, 1, 1.1, 0.9, 0.8], "E2 results (mean of 5 runs; ListenOverflows and SYN retransmissions read from /proc/net/netstat)");
P(`**Transport-layer evidence.** With the 60 s and 10 s windows there were 0 listen overflows and 0 SYN retransmissions, even with backlog 128. The login p95 was about 3 ms, so the target (p95 < 2 s, failures < 0.5%) is met with a large margin. When we squeezed the accept queue to 16 and sent all 2,000 logins within 1 s, the kernel counted on average ${g("E2","backlog16_T1","ListenOverflows",1)} listen overflows and ${g("E2","backlog16_T1","TCPSynRetrans",1)} SYN retransmissions, and exactly that many connections took more than 0.9 s to set up. This is the 1 s SYN retransmission timer: the dropped client waited 1 s and tried again. Every client still got in (0% failures).`);
P(`**The 1-second burst problem is ours, not TCP's.** In the 1 s runs, login p95 was about ${fmt(val("E2","backlog4096_T1","login_p95_ms")/1000,1)} s for all backlogs, but TCP was not the cause (no overflows with backlog 4096). The cause is the per-IP login token bucket (100/s, burst 400): the first 400 lab students log in at once, the other 600 receive BUSY and retry over the next ~6-10 s. This is a real trade-off between security and NAT users. Section 9 recommends a fix.`);

H2("6.3 E3: Deadline spike, flush policy and TCP_NODELAY");
img(path.join(CH, "e3.png"), 5.4, "E3: slowest SUBMIT acknowledgement (2,000 submits in 5 s)");
table(["Configuration", "SUBMIT p50 (ms)", "SUBMIT p95 (ms)", "Slowest (ms)", "Submitted", "Lost", "Avg. requests per fsync"], [
  ["Per-save flush, NODELAY on", g("E3","per_save_nodelay1","submit_p50_ms",2), g("E3","per_save_nodelay1","submit_p95_ms",2), gpm("E3","per_save_nodelay1","submit_max_ms",1), "2000 / 2000", "0", fmt(D.batch_per_save,2)],
  ["Group commit, NODELAY on", g("E3","group_nodelay1","submit_p50_ms",2), g("E3","group_nodelay1","submit_p95_ms",2), gpm("E3","group_nodelay1","submit_max_ms",1), "2000 / 2000", "0", fmt(D.batch_group,2)],
  ["Group commit, client sends header and body separately, NODELAY off", g("E3","group_split_nodelay0","submit_p50_ms",2), g("E3","group_split_nodelay0","submit_p95_ms",2), gpm("E3","group_split_nodelay0","submit_max_ms",1), "2000 / 2000", "0", "-"],
], [2.6, 1, 1, 1.2, 1, 0.6, 1.1], "E3 results (mean of 5 runs)");
P(`**Durability cost.** All 2,000 submissions in every run were acknowledged within about 5 s of the first one being sent, and none were lost. On this virtual disk an fsync takes well under 1 ms, so even per-save flushing handles 400 commits/s. Group commit cut the worst case from ${g("E3","per_save_nodelay1","submit_max_ms",0)} ms to ${g("E3","group_nodelay1","submit_max_ms",0)} ms. The average batch was only ${fmt(D.batch_group,2)} requests per fsync because the queue was rarely more than one deep. On a slow disk (for example a 5-10 ms fsync on a spinning or network disk) per-save flushing would cap the server at 100-200 commits/s, below the 400/s spike, and group commit would then be essential. That is why we keep group commit: it costs nothing when the disk is fast and saves us when it is slow.`);
P(`**Nagle + delayed ACK.** When the client writes the 4-byte header and the body in two separate writes and Nagle is on, the body is held until the header is acknowledged, and the server delays that ACK. Every request then took about ${g("E3","group_split_nodelay0","submit_p50_ms",0)} ms instead of about 1 ms. Note also that Jain's index became 1.0 in this case: everyone was equally slow. Fairness alone is not a good metric.`);

H2("6.4 E4: TIME_WAIT and port exhaustion");
img(path.join(CH, "e4c.png"), 5.2, "E4: client-side TIME_WAIT sockets (peak) for 300 clients doing about 640 requests/s");
table(["Mode", "Server TIME_WAIT (peak)", "Client TIME_WAIT (peak)", "SAVE mean (ms)", "Server CPU (%)"], [
  ["Persistent connection", g("E4","persistent","tw_server_peak",0), g("E4","persistent","tw_client_peak",0) + " (left from earlier runs)", g("E4","persistent","save_mean_ms",2), g("E4","persistent","cpu_pct",1)],
  ["New connection per request, client closes", g("E4","perreq_client_closes","tw_server_peak",0), g("E4","perreq_client_closes","tw_client_peak",0), g("E4","perreq_client_closes","save_mean_ms",2), g("E4","perreq_client_closes","cpu_pct",1)],
  ["New connection per request, server closes", g("E4","perreq_server_closes","tw_server_peak",0), g("E4","perreq_server_closes","tw_client_peak",0), g("E4","perreq_server_closes","save_mean_ms",2), g("E4","perreq_server_closes","cpu_pct",1)],
], [2.4, 1.2, 1.7, 1, 1], "E4 results (TIME_WAIT counted from /proc/net/tcp, state 06)");
P(`**Observation.** TIME_WAIT always lands on the side that closes first. When the server closed first, about ${g("E4","perreq_server_closes","tw_server_peak",0)} TIME_WAIT sockets collected on the server's port; when the client closed first the server had none. Each run made about 9,900 connections in about 17 s. Because a TIME_WAIT socket lives 60 s and runs were about 20 s apart, sockets from 2-3 runs overlapped, which matches the client peak of about ${fmt(val("E4","perreq_client_closes","tw_client_peak")/1000,0)}k (2.4 x 9,900). This also confirms the 60 s TIME_WAIT time. Per-request connections also cost CPU: ${g("E4","perreq_client_closes","cpu_pct",0)}% versus ${g("E4","persistent","cpu_pct",0)}% for the same work, because every request needs a handshake, a RESUME and a close.`);
P("**About `tcp_fin_timeout`.** A common belief is that lowering `tcp_fin_timeout` shortens TIME_WAIT. We tested it: one script opens 300 connections, the client closes each one first, and we count the TIME_WAIT sockets every 5 s.");
table(["Seconds after closing", "0-55", "60", "65"], [
  ["tcp_fin_timeout = 60 (default)", "300", "300", "0"],
  ["tcp_fin_timeout = 10", "300", "31", "0"],
], [3, 1.2, 1, 1], "TIME_WAIT sockets over time (one run per setting, sampled every 5 s)");
P("With the setting at 10, the sockets still lasted about 60 s. The small difference at the 60 s sample is only because the 300 connections were closed over about 1 s. This agrees with the Linux source: `tcp_fin_timeout` controls FIN_WAIT_2, while TIME_WAIT is the fixed constant `TCP_TIMEWAIT_LEN` = 60 s.");

H2("6.5 E5: Failures, crash and recovery");
table(["Run type", "Acked saves checked", "Lost", "Wrong", "Lost submits", "Reconnects", "Recovery after restart"], [
  ["5% disconnects per save", g("E5","disconnects_only","verify_acked_saves",0), "0", "0", "0", g("E5","disconnects_only","reconnects",0), "-"],
  ["5% disconnects + server SIGKILL at t = 30 s, restart 2 s later", g("E5","disconnects_plus_crash","verify_acked_saves",0), "0", "0", "0", g("E5","disconnects_plus_crash","reconnects",0), gpm("E5","disconnects_plus_crash","recovery_s",1) + " s"],
], [2.6, 1.2, 0.6, 0.6, 0.8, 1, 1.3], "E5 results (mean of 5 runs; Lost/Wrong are 0 in every single run)");
P(`**What happened.** In every one of the 10 runs, every SAVE and SUBMIT the clients saw acknowledged was found in the database with exactly the right content, and the latest answer for each question was correct. In the disconnect-only runs the server also received 505-543 duplicate SAVEs per run (server counter saves_dup) (lost ACKs followed by retries). They were answered with dup=true and stored once. After the crash, all ~2,000 clients reconnected with RESUME in about ${g("E5","disconnects_plus_crash","recovery_s",1)} s. Because of the exponential backoff with jitter, the reconnection storm was spread out and the server did not have to reject anyone (0 BUSY replies). All 2,000 students still submitted.`);

H2("6.6 E6: Heterogeneous clients (campus, broadband, mobile) - lab plan, not yet measured");
P("This needs `tc netem`, which our VM does not allow. The script `labnet/emulate_paths.sh` sets the three profiles from the assignment (100 Mbit/2 ms/0%, 10 Mbit/15 ms/0.1%, 2 Mbit/60±20 ms/2%). Procedure: put each client group in its own Docker network or Mininet host, apply the script, run `loadgen.py` with the realistic model (60 s arrival, 30 s saves, 20 s heartbeats), and collect `ss -ti` every 5 s for RTT, cwnd and retransmissions. Then unplug 5% of mobile hosts (drop all packets with `iptables`) and measure how long the server takes to close them. Expected values from Section 7: mobile login about 0.13 s plus about 43 ms average extra from SYN loss, with about 4% of mobile connects taking more than 1 s; dead mobile peers closed after at most 75 s by the idle timeout.");

H2("6.7 E7: Security hardening (slow clients and NAT) - measured part");
P("These tests were run only inside our own isolated VM, against our own server. We did not run any test on a university or production network.");
table(["Configuration", "Legit login p95 (ms)", "Legit SAVE p99 (ms)", "Students who gave up", "Peak FDs", "Peak threads", "Slow client held conn. (s)"], [
  ["V3 + 1,000 slow clients, read timeout 10 s", g("E7","slow_defended_async","login_p95_ms",1), g("E7","slow_defended_async","save_p99_ms",1), g("E7","slow_defended_async","gave_up",0), g("E7","slow_defended_async","fds_peak",0), g("E7","slow_defended_async","threads_peak",0), g("E7","slow_defended_async","slow_hold_mean_s",1)],
  ["V3 + 1,000 slow clients, no read timeout", g("E7","slow_undefended_async","login_p95_ms",1), g("E7","slow_undefended_async","save_p99_ms",1), g("E7","slow_undefended_async","gave_up",0), g("E7","slow_undefended_async","fds_peak",0), g("E7","slow_undefended_async","threads_peak",0), g("E7","slow_undefended_async","slow_hold_mean_s",1)],
  ["V1 + 1,000 slow clients, no read timeout", g("E7","slow_undefended_threaded","login_p95_ms",1), g("E7","slow_undefended_threaded","save_p99_ms",1), g("E7","slow_undefended_threaded","gave_up",0), g("E7","slow_undefended_threaded","fds_peak",0), g("E7","slow_undefended_threaded","threads_peak",0), g("E7","slow_undefended_threaded","slow_hold_mean_s",1)],
  ["NAT lab, limit only before login (ours)", g("E7","nat_tokenaware_limit300","login_p95_ms",1), g("E7","nat_tokenaware_limit300","save_p99_ms",1), g("E7","nat_tokenaware_limit300","gave_up",0), g("E7","nat_tokenaware_limit300","fds_peak",0), "-", "-"],
  ["NAT lab, naive limit of 300 per IP", g("E7","nat_naive_ip_limit300","login_p95_ms",1), g("E7","nat_naive_ip_limit300","save_p99_ms",1), g("E7","nat_naive_ip_limit300","gave_up",0), g("E7","nat_naive_ip_limit300","fds_peak",0), "-", "-"],
], [2.6, 1, 1, 1, 0.8, 0.8, 1.1], "E7 results (mean of 3 runs; 2,000 legitimate clients, 1,000 of them behind one NAT address)");
P(`**What we see.** With the 10 s half-message timeout, each slow client was closed after about ${g("E7","slow_defended_async","slow_hold_mean_s",0)} s. Without it, each one held its connection for about ${g("E7","slow_undefended_async","slow_hold_mean_s",0)} s, which is the whole time it took to trickle its message. Legitimate students were not hurt in any case here (login p95 about 4 ms, 0 gave up). But without the timeout, V1 needed ${g("E7","slow_undefended_threaded","threads_peak",0)} threads and ${g("E7","slow_undefended_threaded","rss_peak_mb",0)} MB, against 3 threads and ${g("E7","slow_undefended_async","rss_peak_mb",0)} MB for V3. With more slow clients, V1 would run out of threads or memory first. With our NAT-aware limit, the 1,000 lab students behind one address all logged in (0 gave up). `);
P(`**The naive per-IP limit locks out the lab.** When logged-in connections also count against the 300-per-IP limit, only the first 300 of the 1,000 lab students got in straight away. About 700 waited more than 10 s, the lab's slowest login took about 29 s, and about 550 had not saved a single answer when the steady phase ended (counts from the 3 runs). Login p95 over all 2,000 students was ${fmt(val("E7","nat_naive_ip_limit300","login_p95_ms")/1000,1)} s, with about ${g("E7","nat_naive_ip_limit300","busy",0)} BUSY replies per run, while the students with their own address all logged in within 0.1 s. The 0 in the "gave up" column is misleading: waiting students got in only because the run is short and other clients disconnected at the end, which freed places. In a 3-hour exam those places would stay occupied and the other 700 students would be locked out.`);
H3("SYN flood - lab plan, not yet measured");
P("A SYN flood needs raw packets with spoofed addresses, so it may only be run from the attacker host in the isolated lab. Procedure: run the realistic load from the client hosts; from the attacker host send a SYN flood to the server port; repeat with `net.ipv4.tcp_syncookies=0` and `=1`. Record `ListenOverflows`, `TCPReqQFullDrop`, `SyncookiesSent` and the legitimate clients' login latency. Expected result: without cookies, the SYN queue (512 entries here) fills and legitimate SYNs are dropped, so logins take 1 s, 3 s, 7 s or fail; with cookies, legitimate clients connect normally and `SyncookiesSent` rises. Side effect of cookies: window scaling and SACK may be lost for connections made while cookies are active (older kernels), which slows large transfers. This matters little for our small messages.");

H2("6.8 E8: TCP tuning (Nagle, buffers, congestion control)");
P("We ran 300 clients, each saving about every 0.5 s for 12 s, in three configurations. NODELAY was set the same way on both the client and the server.");
img(path.join(CH, "e8.png"), 5.2, "E8: mean SAVE round trip with one or two writes per message, Nagle on or off");
table(["Configuration", "SAVE mean (ms)", "SAVE p99 (ms)"], [
  ["One write per message, NODELAY off", gpm("E8","onewrite_nodelay0","save_mean_ms",2), g("E8","onewrite_nodelay0","save_p99_ms",1)],
  ["Header and body in two writes, NODELAY off", gpm("E8","split_nodelay0","save_mean_ms",2), g("E8","split_nodelay0","save_p99_ms",1)],
  ["Header and body in two writes, NODELAY on", gpm("E8","split_nodelay1","save_mean_ms",2), g("E8","split_nodelay1","save_p99_ms",1)],
], [3.5, 1.5, 1.5], "E8 results (mean of 5 runs)");
P(`**What we see.** Two writes with Nagle on raised the mean SAVE time from ${g("E8","onewrite_nodelay0","save_mean_ms",2)} ms to ${g("E8","split_nodelay0","save_mean_ms",2)} ms. Setting TCP_NODELAY brought it back to ${g("E8","split_nodelay1","save_mean_ms",2)} ms, although the client still used two writes. This matches the effect seen in E3 at 2,000 clients.`);
P("**Conclusion.** Nagle only hurts when a message is sent in more than one write. Our own client and server always send a message in one write, so they are safe either way, but we cannot control every client. We therefore set TCP_NODELAY on the server and in our client. The cost is a few more small packets, which is not a problem because our messages are small and infrequent.");
P("**Buffers and congestion control (not measurable on loopback).** The paper is about 38 KB. On the mobile path (2 Mbit/s, RTT about 120 ms) the bandwidth-delay product is 2,000,000/8 x 0.12 ≈ 30 KB, so Linux's default auto-tuned buffers (receive up to 6 MB) are already big enough; making them bigger would only add memory and queueing. With an initial window of 10 segments (about 14 KB), slow start needs about 3 round trips, so the download takes about 0.36 s + 0.15 s transmission ≈ 0.5 s. With 2% loss and about 27 packets, the chance of at least one loss is 1 - 0.98^27 ≈ 42%; most losses are repaired by fast retransmit (+1 RTT), but a lost last packet can cost an RTO of about 1 s or more. Comparing CUBIC and BBR for the paper download on the mobile profile is part of the lab plan.");

// ======================= 7. MODEL =======================
H1("7. Analytical Capacity Model vs Measurements");
H2("7.1 Queue sizing for the start burst");
P("Arrival rate λ = N / T. The time a connection spends in the SYN queue is about one RTT; in the accept queue it is the time until the server calls accept(). By Little's law, average queue length = λ x time in queue. We size for the worst path (mobile RTT ≈ 120 ms + 2 x 20 ms jitter ≈ 160 ms) and add a safety factor of 3 for the randomness of arrivals.");
table(["Burst", "λ (conn/s)", "SYN queue = λ x 0.16 s", "Accept queue = λ x 5 ms", "With x3 safety", "Measured on loopback"], [
  ["2,000 in 60 s", "33", "5", "0.2", "SYN 16, accept 1", "0 overflows (backlog 128 and 4096)"],
  ["2,000 in 10 s", "200", "32", "1", "SYN 96, accept 3", "0 overflows (backlog 128 and 4096)"],
  ["2,000 in 1 s", "2,000", "320", "10", "SYN 960, accept 30", `backlog 16: ${g("E2","backlog16_T1","ListenOverflows",0)} overflows; 128: ${g("E2","backlog128_T1","ListenOverflows",0)}`],
], [1.2, 0.9, 1.4, 1.4, 1.4, 1.8], "Queue sizing for the start burst");
P(`The model agrees with the measurements: backlog 128 was enough even for the 1 s burst on loopback (where the RTT is tiny), and backlog 16 overflowed. The overflows mean the accept delay during that burst was at times longer than 16 / 2,000 = 8 ms, because the event loop was busy with logins. For the real network, the SYN queue needs room for about 1,000 entries in the worst case, which is why we recommend tcp_max_syn_backlog = 4096 (the measured default here is only 512) and backlog = somaxconn = 4096.`);
H2("7.2 Little's law");
table(["Phase", "λ (req/s)", "W measured (ms)", "L = λW predicted", "L observed"], [
  ["Steady state (2,000 x (1/30 + 1/20))", fmt(D.little.lam_steady, 0), fmt(D.little.w_steady_ms, 2), fmt(D.little.L_steady, 2), "0 in most 1-s samples (not measured exactly)"],
  ["Deadline spike (2,000 in 5 s)", fmt(D.little.lam_spike, 0), fmt(D.little.w_spike_ms, 2), fmt(D.little.L_spike, 2), `${fmt(D.little.L_spike_observed, 2)} (mean of ${D.little.n_samples} one-second samples of in-flight + store queue)`],
], [2.4, 1, 1.2, 1.3, 2.4], "Little's law check");
P("The observed number in the system during the spike is close to the prediction. Both are below 1, which means the server is idle most of the time even at the deadline. The small difference is expected: our samples are taken once per second, and W measured at the client also includes client-side time.");
H2("7.3 Server capacity as an M/M/1 queue");
P("The asyncio server runs Python code on one core, so we model it as M/M/1. Utilisation ρ is the measured server CPU share. Using the light-load time W0 at 100 clients, the model predicts W = W0 (1 - ρ0) / (1 - ρ).");
table(["Clients", "λ (req/s)", "ρ (measured CPU)", "CPU per request (ms)", "W predicted (ms)", "W measured (ms)"],
  D.mm1.map((x) => [String(x.n), fmt(x.lam, 0), fmt(x.rho, 2), fmt(x.D_ms, 2), fmt(x.pred, 2), fmt(x.meas, 2)]),
  [1, 1, 1.2, 1.3, 1.3, 1.3], "M/M/1 prediction vs measurement (E1, V3)");
P(`**Where the model breaks down.** The model predicts more delay than we measured, and the gap grows with load. The reason is that the CPU cost per request is not constant: it falls from about 0.51 ms at 100 clients to about 0.27 ms at 2,000, because fixed costs (waking the event loop, waking the writer thread, each commit) are shared by more requests when the server is busy. M/M/1 assumes a constant mean service time, so it is pessimistic here. It would become accurate again near saturation. With about ${fmt(D.service_demand_ms,2)} ms per request, one core saturates near ${fmt(D.max_rate,0)} requests/s. At the real rate of 0.083 requests/s per student, CPU alone would allow tens of thousands of students. In practice other limits come first: file descriptors, memory for buffers and the campus uplink.`);
H2("7.4 TIME_WAIT estimate");
P("Number of TIME_WAIT sockets ≈ connection rate x 60 s. With per-request connections, 2,000 students at 0.083 requests/s make 167 connections/s, so about 10,000 TIME_WAIT sockets. Every connection from one source IP to the server's IP and port needs its own ephemeral port. The default range gives 60,999 - 32,768 + 1 = 28,232 ports, so one source IP can make at most 28,232 / 60 s ≈ 470 new connections/s to the server. A lab of 1,000 students behind one NAT address at 0.083 requests/s each needs 83/s, which fits, but a retry storm or a shorter save interval could exhaust the NAT's ports. With persistent connections each student uses one connection for the whole exam, so this problem disappears. In E4 the measured carry-over (about 2.4 runs x 9,900 connections) matches the 60 s lifetime.");
H2("7.5 Connection setup under SYN loss");
P("If each packet is lost with probability p, the handshake fails when either the SYN or the SYN-ACK is lost: q = 1 - (1 - p)². Linux retries after 1, 2, 4, 8 ... s, so the total extra wait after k failures is 1, 3, 7, 15 s. Expected extra delay = Σ q^k (1 - q) x (2^k - 1).");
table(["Packet loss p", "Handshake failure q", "Expected extra delay", "P(setup > 1 s)", "P(setup > 3 s)"],
  D.syn.map((s) => [`${fmt(s.p * 100, 1)}%`, `${fmt(s.q * 100, 2)}%`, `${fmt(s.extra_ms, 0)} ms`, `${fmt(s.p_over1 * 100, 2)}%`, `${fmt(s.p_over3 * 100, 3)}%`]),
  [1.2, 1.4, 1.4, 1.2, 1.2], "Setup delay under SYN loss");
P("For the mobile group (2% loss) about 4% of connection attempts take over 1 s, so about 16 of the 400 mobile students will see a 1 s delay at login and about 0.6 will see 3 s. The overall login p95 target (2 s) is still met, but the mobile p99 is not, and nothing in the server can fix this. The only help is fewer handshakes, which is another reason to keep one persistent connection.");
H2("7.6 Dead-peer detection time");
table(["Method", "Settings", "Worst-case detection time", "Traffic cost per student"], [
  ["TCP keep-alive, Linux default", "7200 s idle + 9 x 75 s", "2 h 11 min", "~0"],
  ["TCP keep-alive, ours", "60 s idle + 3 x 10 s", "90 s", "only when idle"],
  ["Application heartbeat + idle timeout, ours", "heartbeat 20 s, close after 75 s of silence", "75 s", "about 200 bytes per 20 s ≈ 36 KB per hour"],
], [2.2, 2, 1.5, 1.8], "Dead-peer detection");
P("The heartbeat also keeps NAT mappings alive (many mobile NATs drop idle TCP mappings after a few minutes) and gives the client the server's remaining time. A student on a poor mobile link can miss 3 heartbeats in a row before being closed, and even then they simply RESUME without losing anything.");

// ======================= 8. SECURITY =======================
H1("8. Security Hardening and Its Side Effects");
table(["Defence", "Setting", "Protects against", "Side effect / who pays", "Evidence"], [
  ["SYN cookies", "tcp_syncookies = 1", "SYN flood", "Some TCP options can be lost while cookies are in use", "Lab plan (6.7)"],
  ["Big SYN and accept queues", "backlog = somaxconn = tcp_max_syn_backlog = 4096", "Start burst, small floods", "A few MB of kernel memory", "E2"],
  ["Half-message read timeout", "10 s after first byte", "Slow (trickle) clients", "A client on a very slow link must send a whole message (< 64 KB) in 10 s; fine for 2 Mbit/s", "E7"],
  ["Pre-login timeout", "15 s", "Idle connections that never log in", "-", "E7"],
  ["Max message size", "64 KB", "Memory exhaustion", "Long answers must be split; we cap answers at 8,000 characters", "Unit test"],
  ["Per-IP limit before login only", "300 unauthenticated connections per IP", "One host opening thousands of connections", "A huge NAT lab connecting all at once could hit it (counting logged-in connections too locks the lab out)", "E7"],
  ["Per-IP login rate", "100/s, burst 400", "Login floods, password guessing", "Slows down a 1,000-student NAT lab logging in within 1 s", "E1, E2"],
  ["Per-session limits", "2 connections, 2 saves/s (burst 10)", "Buggy clients sending too much", "None for normal clients", "-"],
  ["Global caps", "4,000 connections, 3,000 in-flight", "Overload", "Clients get BUSY + retry_after_ms and back off", "E1"],
], [1.3, 1.5, 1.3, 1.9, 0.8], "Defences and their side effects");
P("**The NAT problem in one sentence:** a limit per IP address treats a whole lab as one user, so we only use loose per-IP limits before login, and after login every limit is per session token (per student).");

// ======================= 9. TRADE-OFFS =======================
H1("9. Trade-offs and Recommended Configuration");
H2("9.1 Answers to the design questions (Section 3.5)");
N([
  `**Which concurrency model?** V3 (asyncio). Both met all latency targets at 2,000 clients, but V3 used ${g("E1","async_2000","rss_peak_mb",0)} MB and 3 threads versus ${g("E1","threaded_2000","rss_peak_mb",0)} MB and ${g("E1","threaded_2000","threads_peak",0)} threads, and slow clients cost it only a socket, not a thread. V1 degrades first, from memory and thread count; V3 degrades when one core is full (about ${fmt(D.max_rate,0)} requests/s by our model).`,
  "**Who closes, and when?** The client closes after its SUBMIT is acknowledged, so TIME_WAIT is on the client side (E4). The server only closes broken, idle or abusive connections.",
  "**Timeouts?** Pre-login 15 s, idle 75 s (three missed 20 s heartbeats), half-message 10 s, keep-alive 60 s + 3 x 10 s. A student on a poor mobile link is not punished: a short outage only causes a RESUME, and the idle timeout is long enough for several lost heartbeats.",
  "**Limits for NAT labs?** Per IP only before login (300 connections, 100 logins/s with burst 400); after login, per session. For known campus NAT addresses we recommend raising the login burst to 1,500 so a whole lab can log in at once (E2 showed the current value delays a 1-second burst by several seconds).",
  `**Flush policy?** SQLite WAL with synchronous=FULL and group commit. Measured cost at the deadline: SUBMIT p95 about ${g("E3","group_nodelay1","submit_p95_ms",1)} ms. Group commit protects us if the disk is slower than ours.`,
  "**Overload behaviour?** Reject early and politely: BUSY with retry_after_ms when connection or in-flight caps are reached. The client waits with backoff and jitter and keeps its unsent answers. We prefer rejecting to queueing without limit, because an unbounded queue only turns overload into long timeouts for everyone.",
  `**Reconnection storms?** Client-side exponential backoff (0.5 s doubling to 8 s) with random jitter (x0.5 to x1.5). After a server crash 2,000 clients were back in about ${g("E5","disconnects_plus_crash","recovery_s",1)} s without any BUSY replies (E5).`,
]);
H2("9.2 Recommended configuration");
table(["Area", "Recommended value"], [
  ["Server model", "V3 asyncio, one process"],
  ["Kernel", "somaxconn 4096, tcp_max_syn_backlog 4096, tcp_syncookies 1, tcp_synack_retries 3, ulimit -n 20000"],
  ["Socket", "listen backlog 4096, TCP_NODELAY on, SO_KEEPALIVE with 60/10/3"],
  ["Application timeouts", "heartbeat 20 s, idle 75 s, pre-login 15 s, half-message 10 s"],
  ["Durability", "SQLite WAL, synchronous=FULL, group commit (max 512 per batch)"],
  ["Limits", "4,000 connections, 3,000 in-flight, 300 pre-login per IP, login 100/s burst 400 per IP (1,500 for campus NAT), 2 connections and 2 saves/s per session"],
  ["Connections", "One persistent connection per student; client closes at the end"],
  ["Client", "Backoff 0.5-8 s with jitter, same seq on retries, RESUME after every reconnect"],
], [1.6, 5.4], "Recommended configuration");
H2("9.3 What each stakeholder gets, and what we traded away");
table(["Stakeholder", "What they get", "What was traded away"], [
  ["Students", "Fast login (p95 ~3 ms at 60 s arrival), 0 lost answers, RESUME after outages", "A whole NAT lab logging in within 1 s may wait a few seconds (fix: raise campus limit)"],
  ["Exam cell", "Server-side timer, every SUBMIT stored (2,000/2,000 in all runs)", "About 1 ms extra per request for the fsync"],
  ["IT security", "Slow-client and overload protection, SYN cookies", "Limits are looser than a pure per-IP policy because of NAT"],
  ["Network admins", "One connection per student, tiny steady traffic (~170 req/s total)", "Paper download at the start is the only burst (~76 MB if all 2,000 download at once)"],
  ["Management", "Runs on one 2-vCPU VM", "No redundancy: a crash costs ~2 s of service (no data). A standby server would cost more"],
  ["Helpdesk", "Every rejection has a clear reason and retry time; per-second metrics", "A few more settings to document"],
], [1.4, 3, 3], "Trade-offs per stakeholder");

// ======================= 10. ETHICS =======================
H1("10. Ethical Considerations, Limitations and Lessons Learned");
H2("10.1 Ethics");
B([
  "All load and slow-client tests targeted only our own server inside our own isolated VM. No traffic was sent to any university or production system.",
  "The SYN flood test is only described as a plan; it must be run only from the attacker host inside the isolated lab, as required by the undertaking.",
  "Our load generator uses fake student IDs; no real student data was used.",
]);
H2("10.2 Limitations");
B([
  "Loopback only: no real delay, loss or bandwidth limits. E6, the SYN flood part of E7 and the buffer/congestion-control part of E8 still need to be run in the lab.",
  "Server and load generator shared 2 vCPUs, which makes latencies slightly higher and noisier.",
  "The fast virtual disk made fsync cheap; a slower disk would show a bigger difference between per-save and group commit.",
  "TIME_WAIT counts can carry over between runs that are less than 60 s apart.",
  "E7 used 3 repetitions instead of 5 because each slow-client run lasts longer. The TIME_WAIT lifetime test was run once per setting.",
]);
H2("10.3 Lessons learned");
B([
  "Most TCP problems we expected (accept-queue overflow, TIME_WAIT) did not appear with sensible settings and persistent connections. The real bottleneck was our own security limit, so every defence must be tested with legitimate NAT users.",
  "A queue overflow is easy to recognise: latencies jump to exactly 1 s, 3 s, 7 s.",
  "Idempotency with client sequence numbers made crash recovery simple: the client just resends, and the server just ignores duplicates.",
  "Fairness metrics can mislead: everyone being equally slow (Nagle case) gives a perfect Jain's index.",
]);

// ======================= 11. REFERENCES =======================
H1("11. References and Declaration of Tools and AI Assistance");
H2("11.1 References");
N([
  "RFC 9293, Transmission Control Protocol (TCP), 2022.",
  "RFC 1122, Requirements for Internet Hosts - Communication Layers (keep-alive), 1989.",
  "RFC 6298, Computing TCP's Retransmission Timer, 2011.",
  "RFC 5681, TCP Congestion Control, 2009.",
  "RFC 4987, TCP SYN Flooding Attacks and Common Mitigations, 2007.",
  "Linux kernel documentation, ip-sysctl (somaxconn, tcp_max_syn_backlog, tcp_syncookies, tcp_fin_timeout, keep-alive settings).",
  "SQLite documentation: Write-Ahead Logging and PRAGMA synchronous.",
  "Python documentation: asyncio streams, socket, threading.",
  "R. Jain, D. Chiu, W. Hawe, A Quantitative Measure of Fairness and Discrimination for Resource Allocation in Shared Computer Systems, DEC-TR-301, 1984.",
]);
H2("11.2 Tools and AI assistance");
P("Third-party software used: Python 3.13 standard library (asyncio, socket, sqlite3, threading), matplotlib for charts, Graphviz for diagrams. No third-party code was copied into the server.");
P("**AI assistance:** An AI assistant (Claude, by Anthropic) was used to help write the server, load generator, experiment scripts and this report, and to run the loopback experiments. This is declared as required by the integrity rules. Both group members must be able to explain every module and result in the viva.");

// ======================= CONTRIBUTION =======================
pageBreak();
H1("Individual Contribution Statement and Ethics Undertaking");
table(["Member", "Main tasks"], [
  ["Mohid Bin Zubair", "Protocol and framing, V1 and V3 servers, session/resume and idempotency, durable store, unit tests, experiments E1, E3, E5"],
  ["Muhammad Hassan", "Load generator, limits and security tests, experiment runner and metrics, experiments E2, E4, E7, E8, analytical model"],
  ["Both", "Problem analysis, stakeholder matrix, trade-off discussion, report writing and review"],
], [1.8, 5.2], "Contribution of each member");
P("**Ethics undertaking:** We confirm that the attack-style techniques in this assignment (SYN flood, slow clients, connection floods) were and will be used only inside an isolated lab network, and never on any production or university network.");
P("Signature: ______________________   Mohid Bin Zubair          Date: ____________");
P("Signature: ______________________   Muhammad Hassan          Date: ____________");

// ======================= DOCUMENT =======================
const numbering = { config: [
  { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
  ...numRefs.map((r) => ({ reference: r, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] })),
] };
const hstyle = (size, color, before, after) => ({ run: { font: FONT, size, bold: true, color }, paragraph: { spacing: { before, after }, keepNext: true, keepLines: true } });
const doc = new Document({
  creator: "Mohid Bin Zubair, Muhammad Hassan",
  title: "Assignment 3 - Online Exam Server",
  features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: 22 } }, title: hstyle(40, "000000", 0, 120), heading1: hstyle(30, "1F4E79", 360, 140), heading2: hstyle(25, "2A6F97", 240, 100), heading3: hstyle(23, "333333", 200, 80) },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, ...hstyle(30, "1F4E79", 360, 140), paragraph: { spacing: { before: 360, after: 140 }, keepNext: true, keepLines: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, ...hstyle(25, "2A6F97", 240, 100), paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, keepLines: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true, ...hstyle(23, "333333", 200, 80), paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, keepLines: true, outlineLevel: 2 } },
    ],
  },
  numbering,
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Assignment 3 - Mohid Bin Zubair, Muhammad Hassan - page ", size: 18, color: "666666" }), new TextRun({ children: [PageNumber.CURRENT], size: 18, color: "666666" })] })] }) },
    children,
  }],
});
module.exports = { doc, setE7: null };
const e7 = process.env.E7_TEXT || "";
Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(process.argv[2] || path.join(__dirname, "out.docx"), buf);
  console.log("written");
});
