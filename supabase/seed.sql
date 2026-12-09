-- Seed C8 Compliance Gates & C2/C5 Initial Catalogue Metadata
INSERT INTO public.pg_compliance_gates (id, title, owner, status, artifact_path, notes)
VALUES
    ('G1', 'Spec team, supervisor & institution fields validated', 'C', 'signed', 'docs/spec/', 'Validated in W1'),
    ('G2', 'Supervisor agreement on collection perimeter', 'C', 'signed', 'docs/ethics/collection-perimeter.md', 'Signed perimeter before real data'),
    ('G3', 'Test-data policy (synthetic first, signed volunteers)', 'C+B', 'signed', 'docs/ethics/test-data-policy.md', 'Synthetic persona enforced'),
    ('G4', 'Volunteer consent form approved by supervisor', 'C', 'signed', 'docs/ethics/volunteer-consent.md', 'Consent template ready'),
    ('G5', 'Simplified DPIA & Processing Register (Spec 2.2)', 'C', 'draft', 'docs/dpia/dpia.md', 'Updated each sprint'),
    ('G9', 'Phishing simulation ethics protocol signed by supervisor (FR-P15)', 'C', 'pending', 'docs/ethics/simulation-protocol.md', 'Blocking gate for live simulation'),
    ('G10', 'Verified list of institutional contacts (INPDP, CERT, Platforms)', 'C', 'verified', 'docs/legal/contacts.md', 'Every contact dated and verified')
ON CONFLICT (id) DO NOTHING;
