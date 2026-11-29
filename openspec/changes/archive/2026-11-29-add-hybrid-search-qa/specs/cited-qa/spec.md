# Spec Delta — cited-qa

## Purpose

Question answering with machine-enforced citations: claims map to retrieval
hits issued this turn, or the system abstains explicitly. No silent
hallucination.

## ADDED Requirements

### Requirement: Citation enforcement

The QA service SHALL issue numbered evidence keys ([S1]…[Sn]) only for
segments actually retrieved this turn, and SHALL parse the model answer for
such keys. Citations SHALL be persisted only for keys resolving to a real
segment of this turn's evidence. If the model's answer contains no valid
citation, the service SHALL mark the answer abstained with reason
`citation_required`. Fabricated keys (beyond the issued range) SHALL never
appear in persisted citations.

#### Scenario: Grounded answer persists citations
- **WHEN** the LLM answer cites [S2] and evidence had three hits
- **THEN** the persisted answer carries a citation resolving to the second evidence segment with its locator

#### Scenario: UnGrounded answer abstains
- **WHEN** the LLM answer contains no valid citation keys
- **THEN** the answer is persisted as abstained with reason `citation_required`

### Requirement: Explicit abstention modes

When no LLM is configured, the service SHALL abstain with reason
`llm_unconfigured` and still return the retrieved evidence (UI can show
sources without a synthesized answer). When retrieval finds no hits,
it SHALL abstain with `no_evidence`. LLM call failure SHALL abstain with
`llm_unavailable` (stable code; raw error only in logs) — never a crash
and never fabricated content.

#### Scenario: No LLM configured
- **WHEN** a question is asked before any LLM endpoint is configured
- **THEN** the response is an explicit abstention with reason `llm_unconfigured` and includes the evidence hits

#### Scenario: Empty corpus
- **WHEN** a question is asked and retrieval returns no hits
- **THEN** the response abstains with `no_evidence`

### Requirement: Answer persistence and inspection

Each ask SHALL persist the answer row (question, text, abstained,
abstention reason) and its citations (answer → citation → segment chain).
`GET /api/v1/answers/{id}` SHALL return the answer with resolvable
citations; unknown ids SHALL 404.

#### Scenario: Answer resolvable after the fact
- **WHEN** an ask completes and the client fetches the answer id
- **THEN** the stored answer and its citations resolve to real segments with locators

#### Scenario: Unknown answer
- **WHEN** a client requests a nonexistent answer id
- **THEN** the response is 404 `answer_not_found`
