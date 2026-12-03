// Learning content for the Knowledge Base and Check My Understanding. Every track has seven questions.

export const glossary: [string, string][] = [
  ["Fault injection", "Deliberately making a dependency slow, failing, hanging or truncating replies so that the protection around it can be observed. It is controlled and replayable, never random chaos."],
  ["Fault window", "A range of request indexes in which faults may occur. Outside it the dependency behaves normally, which is what lets a run show recovery."],
  ["Circuit breaker", "A guard that stops calls to a failing dependency after consecutive failures. It is closed (calls flow), open (calls refused) or half-open (one probe decides)."],
  ["Half-open probe", "The single trial call allowed after the cool-down. Success closes the breaker; failure opens it for another full cool-down."],
  ["Bounded retry", "A capped number of extra attempts, only for retryable categories and only while the request deadline still holds."],
  ["Full jitter", "Backoff drawn uniformly between zero and the exponential ceiling, so many callers do not retry in lock-step."],
  ["Bulkhead", "A concurrency compartment. Attempts beyond its limit are shed at once, so one slow dependency cannot absorb every worker."],
  ["Timeout", "The longest the caller will wait for one attempt. It bounds a single call; a deadline bounds the whole request."],
  ["Deadline", "The time budget for a whole request. Retries stop when the next attempt would start after it."],
  ["Fallback", "A clearly degraded answer served when no usable reply arrives. It is reported as degraded, never as success."],
  ["Unknown outcome", "A side effect that may have committed but whose reply was lost, and which cannot be deduplicated. It is terminal: never retried, never reported as success."],
  ["Idempotency key", "A client-chosen key that makes a repeated request return the original result instead of committing twice."],
  ["Attempt budget", "A run-level ceiling on total attempts. When it is spent, the remaining work is cancelled with a visible reason."],
  ["Virtual time", "Simulated milliseconds carried through the run instead of real sleeps. It makes runs fast and reproducible, and it is not a latency benchmark."],
  ["Served rate", "Requests that succeeded, with or without a retry, divided by all requests. Degraded answers are not counted here."],
  ["Answered rate", "Requests that returned any usable answer, including degraded ones, divided by all requests."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "Typed HTTP routes with generated OpenAPI. Every operation carries a summary, and the API Explorer reads the live schema.", "API"],
  ["Pydantic v2", "Strict request contracts. Extra fields and out-of-range knobs are rejected before any run starts.", "Contracts"],
  ["PostgreSQL with SQLAlchemy 2 async", "Durable run records and tenant-scoped idempotency keys. Records are JSONB and hold no request content beyond purpose and correlation.", "Data"],
  ["Plain Python resilience patterns", "Breaker, retry, bulkhead, timeout and fallback are small modules with no framework. Each state change is a function call you can read and test.", "Patterns"],
  ["Seeded random generator", "One generator per run drives fault draws and backoff jitter, so the same seed always replays the same run.", "Determinism"],
  ["OpenTelemetry", "A span per run, exported when an OTLP endpoint is configured.", "Traces"],
  ["Prometheus client", "Counters for outcomes, attempts, breaker transitions, bulkhead sheds and fallbacks, served to operators only.", "Metrics"],
  ["React 19, Vite and TypeScript", "The lab UI. Animation is CSS and SVG, and it respects reduced-motion settings.", "UI"],
  ["Vitest and Playwright", "Unit tests for the quiz and the animation logic, and browser checks for the animated run.", "Testing"],
  ["LangChain and LangGraph", "Not used here, on purpose. The system under test is a deterministic fixture, so a graph adds nothing the lab needs.", "Deliberately absent"],
];

export const sourceModules = [
  "lab", "stack", "agent", "analysis", "categories", "contracts", "policy", "store", "main",
  "faults", "latency", "errors", "timeouts", "partial",
  "circuit_breaker", "retry", "bulkhead", "timeout", "fallback",
] as const;

export type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const quizzes: Record<string, Question[]> = {
  "Fault Injection": [
    { prompt: "Why does the lab confine faults to a window of request indexes?", options: ["So the dependency is only broken for a short time, which makes recovery observable", "Because the browser cannot display faults outside a window", "To make the run finish sooner"], correct: 0, explanation: "A bounded window gives a before, during and after. Recovery can only be shown if the fault stops." },
    { prompt: "What makes a fault-injection run reproducible?", options: ["A fixed seed for every random draw, so the same settings replay the same attempts", "Running it at night", "Using the real network latency"], correct: 0, explanation: "One seeded generator drives the fault draws and the backoff jitter, so replay is exact." },
    { prompt: "A 503 response arrives before any side effect. How should the stack classify it?", options: ["As an unknown outcome, because the dependency answered", "As unavailable and retryable, because nothing was committed", "As success, because the request was answered"], correct: 1, explanation: "An explicit rejection is safe to retry. Unknown outcomes are for replies lost after a possible commit." },
    { prompt: "Why is a latency fault different from a timeout fault in this lab?", options: ["A latency fault always returns an error", "A latency fault delivers a correct reply late, while a timeout fault gives no reply within the deadline", "They are identical in every respect"], correct: 1, explanation: "Latency is slow but valid. Timeouts model a hang, and some hangs happen after the dependency has committed." },
    { prompt: "What does the fault rate control?", options: ["The probability that an attempt inside the window is faulted", "The number of requests in the run", "The retry limit"], correct: 0, explanation: "Rate is applied per attempt inside the window. A rate of 0.5 faults about half of those attempts." },
    { prompt: "Why does the lab rely on a fixture agent rather than a live model?", options: ["Fixtures are the only way to write tests", "A deterministic stand-in isolates the resilience behaviour from model variability and needs no paid call", "Live models cannot fail"], correct: 1, explanation: "Model variability would blur the cause of a failure. A fixture keeps the cause in the injected fault." },
    { prompt: "What does a partial-response fault exercise?", options: ["Only the rate limiter", "Schema validation of a truncated reply, and whether retry is safe for that reply", "The bulkhead only"], correct: 1, explanation: "A truncated body fails validation. Whether a retry is safe depends on whether the dependency honours the idempotency key." },
  ],
  "Circuit Breakers": [
    { prompt: "A breaker has a failure threshold of three. How many consecutive failures open it?", options: ["One", "Three", "Ten"], correct: 1, explanation: "The breaker counts consecutive failures while closed. The threshold is reached at the third consecutive failure, and any success resets the count." },
    { prompt: "What does an open breaker do with a new call?", options: ["It calls the dependency anyway, to check", "It refuses the call immediately without touching the dependency", "It queues the call for later"], correct: 1, explanation: "An open breaker fails fast. This protects the dependency from load and the caller from waiting." },
    { prompt: "After the cool-down, how many probe calls does a half-open breaker admit?", options: ["All waiting calls at once", "Exactly one", "None until a manual reset"], correct: 1, explanation: "One probe decides the state. Admitting many calls would recreate the overload the breaker prevents." },
    { prompt: "The half-open probe fails. What happens?", options: ["The breaker closes, because it has been tried", "The breaker opens again for a full cool-down", "The breaker stays half-open forever"], correct: 1, explanation: "A failed probe proves the dependency is still unhealthy, so the breaker re-opens." },
    { prompt: "Why are breaker transitions recorded with virtual timestamps?", options: ["So the UI can show the state changes in order and the test can assert them", "Because breakers need a clock to function", "To bill the caller"], correct: 0, explanation: "The transitions are evidence. The UI animates them and the tests assert that recovery happened." },
    { prompt: "Which failures count toward the breaker?", options: ["Only attempts that reached the dependency and failed", "Every request, including ones refused by a full bulkhead", "Only timeouts"], correct: 0, explanation: "A refusal by the breaker or a full bulkhead never reached the dependency, so it does not count." },
    { prompt: "In the default outage, when does recovery show up?", options: ["Only at the end of the run, regardless of the fault window", "After the fault window ends, through a half-open probe that succeeds", "Immediately on the first request"], correct: 1, explanation: "While the window is open, probes fail and re-open the breaker. After it closes, a probe succeeds and the breaker closes." },
  ],
  "Retries and Backoff": [
    { prompt: "Why use full jitter rather than a fixed delay between retries?", options: ["It makes retries slower", "Many callers retrying on the same schedule create synchronised load spikes; jitter spreads them", "Fixed delays are not allowed in Python"], correct: 1, explanation: "Synchronised retries can re-overload a recovering dependency. Random spread reduces that risk." },
    { prompt: "Retry number four with base 50 ms and cap 800 ms. What is the backoff ceiling?", options: ["400 ms", "800 ms", "1600 ms"], correct: 0, explanation: "The ceiling is base times 2 to the power of (n minus 1): 50 times 8 = 400 ms, which is below the 800 ms cap. Full jitter then draws a value between zero and that ceiling." },
    { prompt: "Which category must never be retried?", options: ["A 503 rejection", "A rate limit", "An unknown outcome"], correct: 2, explanation: "An unknown outcome may already have committed, so a retry could duplicate the side effect." },
    { prompt: "What bounds the total time a retry loop may use?", options: ["The retry count alone", "The request deadline: a retry is skipped if the next attempt would start after it", "The browser timeout"], correct: 1, explanation: "Both bounds apply. The count stops endless attempts, and the deadline stops attempts that cannot finish in time." },
    { prompt: "A request is refused by an open breaker. Should the stack retry it?", options: ["Never, because a refusal is final", "Yes, with backoff, so a later attempt can hit the half-open window", "Yes, immediately, with no delay"], correct: 1, explanation: "Circuit-open is retryable with backoff. The backoff gives the cool-down time to pass." },
    { prompt: "What does a retry budget protect against?", options: ["Retries that amplify a failing dependency without limit", "Slow disk writes", "Invalid JSON"], correct: 0, explanation: "Retries multiply load. A bounded count and an attempt budget keep a failing dependency from being hammered." },
    { prompt: "Why does the lab count retries in its summary?", options: ["Retries are free, so they are counted for fun", "Retries cost time and load, and an honest summary shows that cost", "Retries are the only metric"], correct: 1, explanation: "A run that succeeds only because it retried heavily has a hidden cost. The summary shows it." },
  ],
  "Bulkheads, Timeouts and Fallbacks": [
    { prompt: "What does a bulkhead do when its compartment is full?", options: ["It queues every new attempt without limit", "It sheds the excess attempt immediately as bulkhead_full", "It closes the breaker"], correct: 1, explanation: "Shedding keeps a slow dependency from consuming every worker. Shed attempts are fast and visible." },
    { prompt: "What is the difference between a timeout and a deadline?", options: ["There is none", "A timeout bounds one attempt; a deadline bounds the whole request", "A deadline bounds one attempt; a timeout bounds the whole request"], correct: 1, explanation: "Per-attempt timeouts stop a single call from hanging. The deadline stops the request as a whole." },
    { prompt: "A fallback answer is returned after retries fail. How is it reported?", options: ["As succeeded, because the user got an answer", "As degraded, so it is never mistaken for a real success", "As unknown outcome"], correct: 1, explanation: "A degraded answer is useful but not correct. Reporting it honestly is the whole point of the category." },
    { prompt: "Why must fallback not run after an unknown outcome?", options: ["Fallbacks are too slow", "A fallback answer would imply nothing happened, while a write may have committed", "The fallback pattern does not exist"], correct: 1, explanation: "Answering as if nothing happened hides a possible duplicate or a lost write. The caller must reconcile." },
    { prompt: "Without the timeout pattern, what happens to a hung attempt?", options: ["It is cut at the attempt deadline", "The caller waits for the full hang before a failure is reported", "It becomes a fallback"], correct: 1, explanation: "The comparison in the lab shows the cost: longer waits and worse tail latency." },
    { prompt: "Which pattern returns degraded answers when the dependency is down?", options: ["Bulkhead", "Fallback", "Retry"], correct: 1, explanation: "Fallback is the only pattern that answers when nothing better is possible, and it labels the answer clearly." },
    { prompt: "What does the bulkhead admission check approximate in this lab?", options: ["The network interface speed", "Concurrent in-flight attempts at the instant of arrival", "The number of tenants"], correct: 1, explanation: "Admission counts attempts still in flight at that virtual instant. The docs note this approximation." },
  ],
  "Idempotency and Recovery": [
    { prompt: "What does an idempotency key let a retry do safely?", options: ["Commit a second time with a new ticket", "Return the original result, with no new side effect", "Skip the request entirely"], correct: 1, explanation: "The key maps a repeated delivery to the original record, so the side effect happens once." },
    { prompt: "The dependency does not honour idempotency keys, and a reply was lost after a commit. What is the outcome?", options: ["Retried until success", "Unknown outcome, terminal, and never reported as success", "Degraded answer"], correct: 1, explanation: "Without deduplication a retry could create a duplicate. The honest outcome is unknown, which needs reconciliation." },
    { prompt: "A payload is sent again with the same key but different content. What should happen?", options: ["Run the new payload and overwrite the old record", "Refuse with a conflict and run nothing", "Ignore the key"], correct: 1, explanation: "Reusing a key for different work is a client bug. A conflict surfaces it." },
    { prompt: "What is the duplicate-commit metric checking?", options: ["The number of retries", "Commits beyond one per request key", "The latency tail"], correct: 1, explanation: "Duplicate commits are the direct evidence that idempotency held or failed." },
    { prompt: "What must a recovery test prove, beyond the error being gone?", options: ["That the breaker closed again and later requests succeed", "That the logs are long", "That the fault rate is zero"], correct: 0, explanation: "Recovery is a state change: the breaker closes through a probe and normal answers return." },
    { prompt: "Why is a run's audit record important for a failure review?", options: ["It shows who started the run, what it did, and the result, without request content", "It replaces the source code", "It stores the model's private reasoning"], correct: 0, explanation: "Structured audit events support review. They avoid secrets and private content by design." },
    { prompt: "Which is the right first step when a run shows unknown outcomes in production?", options: ["Retry them all automatically", "Reconcile with the dependency before any further write", "Hide them from the summary"], correct: 1, explanation: "Unknown outcomes need reconciliation because the system cannot tell whether the write happened." },
  ],
};
