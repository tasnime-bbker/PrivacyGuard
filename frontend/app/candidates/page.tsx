"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Checkbox, MessageBar, Text, Tooltip } from "@fluentui/react-components";
import { SearchRegular, ShieldCheckmarkRegular } from "@fluentui/react-icons";
import { AppShell } from "../../components/AppShell";
import { WorkflowProgress } from "../../components/WorkflowProgress";
import { api } from "../../src/api";
import { CheckStoppedError } from "../../src/api/client";
import type { Candidate } from "../../src/api/types";
import { useI18n } from "@/lib/i18n";

export default function CandidatesPage() {
  const { tr } = useI18n();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [scraperPlatforms, setScraperPlatforms] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [incomplete, setIncomplete] = useState(false);
  const [stopRequested, setStopRequested] = useState(false);
  const [facebookRequired, setFacebookRequired] = useState(false);
  const [localTesting, setLocalTesting] = useState(false);
  const [skipFacebookForTesting, setSkipFacebookForTesting] = useState(false);
  const [openingFacebook, setOpeningFacebook] = useState(false);
  const [verifyingFacebook, setVerifyingFacebook] = useState<string | null>(null);
  const stopRequestedRef = useRef(false);
  const facebookPopup = useRef<Window | null>(null);

  function closeFacebookPopup() {
    facebookPopup.current?.close();
    facebookPopup.current = null;
    setVerifyingFacebook(null);
  }

  function markStopRequested() {
    closeFacebookPopup();
    stopRequestedRef.current = true;
    setStopRequested(true);
    setError("");
  }

  async function load(retry = false) {
    setLoading(true);
    setError("");
    try {
      const result = await api.discoverCandidates(true, retry);
      setCandidates(result.candidates);
      setScraperPlatforms(result.scraperPlatformIds);
      setIncomplete(result.incomplete);
      setFacebookRequired(result.facebookVerificationRequired);
      setLocalTesting(result.localTesting);
      if (retry) {
        closeFacebookPopup();
        setSelected([]);
        setConfirmed(false);
        setSkipFacebookForTesting(false);
      }
    } catch (reason) {
      if (reason instanceof CheckStoppedError) markStopRequested();
      else if (!stopRequestedRef.current)
        setError(
          reason instanceof Error
            ? reason.message
            : tr("La découverte de profils n'a pas pu se terminer.", "Profile discovery could not be completed.")
        );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    return () => facebookPopup.current?.close();
  }, []);

  async function verifyFacebook(candidate: Candidate) {
    if (openingFacebook) return;
    if (verifyingFacebook === candidate.id && facebookPopup.current && !facebookPopup.current.closed) {
      facebookPopup.current.focus();
      return;
    }
    closeFacebookPopup();
    const popup = window.open("about:blank", "_blank", "popup,width=540,height=720");
    if (!popup) {
      setError(tr("Autorisez les fenêtres contextuelles pour vérifier Facebook.", "Allow popups to verify your Facebook profile."));
      return;
    }
    facebookPopup.current = popup;
    setOpeningFacebook(true);
    setError("");
    try {
      const url = await api.startFacebookVerification(candidate.id);
      if (facebookPopup.current !== popup || popup.closed) return;
      popup.location.replace(url);
      setVerifyingFacebook(candidate.id);
    } catch (reason) {
      if (facebookPopup.current !== popup) return;
      closeFacebookPopup();
      setError(reason instanceof Error ? reason.message : "Facebook verification could not start.");
    } finally {
      setOpeningFacebook(false);
    }
  }

  useEffect(() => {
    if (!verifyingFacebook) return;
    const candidateId = verifyingFacebook;
    const popup = facebookPopup.current;
    let disposed = false;
    let checking = false;

    async function refresh(failure = "") {
      if (checking) return;
      checking = true;
      try {
        const result = await api.facebookVerificationStatus(candidateId);
        if (disposed || facebookPopup.current !== popup) return;
        if (result.status === "verified") {
          setCandidates((current) => current.map((row) => row.id === candidateId ? { ...row, facebookVerified: true } : row));
          setError("");
          closeFacebookPopup();
        } else if (result.status === "failed" || failure) {
          setError(result.message || failure);
          closeFacebookPopup();
        }
      } catch (reason) {
        if (disposed || facebookPopup.current !== popup) return;
        setError(reason instanceof Error ? reason.message : "Facebook verification status is unavailable.");
        closeFacebookPopup();
      } finally {
        checking = false;
      }
    }

    function receive(event: MessageEvent) {
      if (event.origin !== window.location.origin || event.source !== popup
          || event.data?.type !== "privacyguard:facebook-verification") return;
      const failure = event.data.verified === false && typeof event.data.message === "string" ? event.data.message : "";
      void refresh(failure);
    }
    const onFocus = () => void refresh();
    window.addEventListener("message", receive);
    window.addEventListener("focus", onFocus);
    const poll = window.setInterval(() => void refresh(), 5000);
    return () => {
      disposed = true;
      window.removeEventListener("message", receive);
      window.removeEventListener("focus", onFocus);
      window.clearInterval(poll);
    };
  }, [verifyingFacebook]);

  async function runSelected() {
    setRunning(true);
    setError("");
    try {
      const confirmation = await api.confirmCandidates(selected, confirmed, skipFacebookForTesting);
      if (stopRequestedRef.current) return;
      const publicSearch = api.searchExposure(true).catch(() => {});
      if (confirmation.allowedPlatformIds.length) {
        await Promise.all([api.searchPlatforms(confirmation.allowedPlatformIds), publicSearch]);
      } else {
        await publicSearch;
      }
      if (!stopRequestedRef.current) window.location.assign("/results");
    } catch (reason) {
      if (reason instanceof CheckStoppedError) markStopRequested();
      else if (!stopRequestedRef.current)
        setError(reason instanceof Error ? reason.message : tr("La vérification des comptes sélectionnés a échoué.", "The selected account checks could not be completed."));
    } finally {
      setRunning(false);
    }
  }

  async function runPublicOnly() {
    setRunning(true);
    setError("");
    try {
      await api.searchExposure(true);
      if (!stopRequestedRef.current) window.location.assign("/results");
    } catch (reason) {
      if (reason instanceof CheckStoppedError) markStopRequested();
      else if (!stopRequestedRef.current)
        setError(tr("La recherche publique n'a pas pu se terminer.", "The public search could not be completed."));
    } finally {
      setRunning(false);
    }
  }

  const groups = new Map<string, Candidate[]>();
  for (const candidate of candidates) {
    const group = groups.get(candidate.platform);
    if (group) group.push(candidate);
    else groups.set(candidate.platform, [candidate]);
  }
  const hasScraperSelection = candidates.some(
    (candidate) => selected.includes(candidate.id) && scraperPlatforms.includes(candidate.platform)
  );
  const needsFacebookVerification = facebookRequired && !skipFacebookForTesting && candidates.some(
    (candidate) => candidate.platform === "Facebook" && selected.includes(candidate.id) && !candidate.facebookVerified
  );

  return (
    <AppShell requireAuth>
      <main>
        <p className="landing-kicker">
          {tr("SECTION 01 · SELF-SEARCH / COMPTES & SCRAPING", "SECTION 01 · SELF-SEARCH / ACCOUNT MATCHES")}
        </p>
        <h1 className="check-title">{tr("Confirmez vos comptes", "Confirm your accounts")}</h1>
        <p className="check-intro">
          {tr(
            "Vérifiez les profils candidats détectés et confirmez uniquement ceux qui vous appartiennent. Vous pouvez inspecter l'activité publique sur Facebook, Instagram et LinkedIn.",
            "Review possible matches and confirm your profiles. You can check activity on Facebook, Instagram, and LinkedIn."
          )}
        </p>
        <WorkflowProgress
          enabled
          working={loading || running}
          onStopRequested={markStopRequested}
          scrollIntoView={running}
          startingMessage={
            running
              ? tr("Préparation des vérifications de comptes.", "Preparing your account checks.")
              : tr("Recherche des profils sociaux correspondants.", "Finding possible social profiles.")
          }
        />
        {error && (
          <MessageBar intent="error" style={{ marginBottom: 16 }}>
            {error}{" "}
            {(!candidates.length || incomplete) && (
              <Button onClick={() => void load(true)}>{tr("Relancer la découverte", "Retry discovery")}</Button>
            )}
          </MessageBar>
        )}
        {!error && incomplete && !loading && !stopRequested && (
          <MessageBar intent="warning" style={{ marginBottom: 16 }}>
            {tr("Certaines plateformes ont mis trop de temps à répondre.", "Some platforms took too long to respond.")}{" "}
            <Button disabled={running} onClick={() => void load(true)}>
              {tr("Relancer la découverte", "Retry discovery")}
            </Button>
          </MessageBar>
        )}
        {loading ? null : candidates.length ? (
          [...groups]
            .sort(([left], [right]) => left.localeCompare(right))
            .map(([platform, profiles]) => (
              <section className="candidate-platform" key={platform} aria-label={platform}>
                <div className="candidate-platform-heading">
                  <h2>{platform}</h2>
                  {platform === "Facebook" && facebookRequired && localTesting && (
                    <Checkbox
                      checked={skipFacebookForTesting}
                      disabled={running}
                      label={tr("Ignorer la vérification pour le test local", "Skip verification for local testing")}
                      onChange={(_, data) => {
                        const skip = data.checked === true;
                        setSkipFacebookForTesting(skip);
                        if (skip) {
                          closeFacebookPopup();
                          setError("");
                        }
                      }}
                    />
                  )}
                  {!scraperPlatforms.includes(platform) && (
                    <span className="status-stamp">{tr("Correspondance profil", "Profile match")}</span>
                  )}
                </div>
                <div className="ledger">
                  {profiles.map((candidate) => (
                    <div className="candidate-row" key={candidate.id}>
                      <Checkbox
                        checked={selected.includes(candidate.id)}
                        onChange={(_, data) =>
                          setSelected((current) =>
                            data.checked ? [...current, candidate.id] : current.filter((id) => id !== candidate.id)
                          )
                        }
                        aria-label={tr(
                          `Sélectionner ${candidate.displayName ?? "profil"} sur ${platform}`,
                          `Select ${candidate.displayName ?? "profile"} on ${platform}`
                        )}
                      />
                      <div className="candidate-avatar">
                        <span aria-hidden="true">{(candidate.displayName ?? platform).slice(0, 1).toUpperCase()}</span>
                        {(candidate.avatarDataUrl || candidate.imageUrl) && (
                          <img
                            src={candidate.avatarDataUrl ?? candidate.imageUrl}
                            alt=""
                            loading="lazy"
                            referrerPolicy="no-referrer"
                            onError={({ currentTarget }) => {
                              if (candidate.imageUrl && currentTarget.src !== candidate.imageUrl) {
                                currentTarget.src = candidate.imageUrl;
                              } else {
                                currentTarget.hidden = true;
                              }
                            }}
                          />
                        )}
                      </div>
                      <div className="candidate-copy">
                        <Text weight="bold" block>
                          {candidate.displayName ?? tr("Compte possible", "Possible account")}
                        </Text>
                        <a href={candidate.profile} target="_blank" rel="noreferrer">
                          {candidate.profile}
                        </a>
                        {candidate.headline && <Text block>{candidate.headline}</Text>}
                      </div>
                      <div className="candidate-row-actions flex flex-wrap items-center gap-2">
                        <span className="status-stamp">
                          {candidate.confidence}% {tr("correspondance", "name match")}
                        </span>
                        {platform === "Facebook" && facebookRequired && (
                          candidate.facebookVerified ? (
                            <span className="status-stamp">{tr("Facebook vérifié", "Facebook verified")}</span>
                          ) : (
                            <Tooltip
                              relationship="description"
                              content={tr(
                                "PrivacyGuard demande uniquement l’accès au profil Facebook de base pour vérifier votre nom, votre photo et l’identifiant de votre compte dans cette application.",
                                "PrivacyGuard requests only Facebook’s basic profile permission to check your name, photo, and app-scoped account ID and verify this profile belongs to you."
                              )}
                            >
                              <Button
                                size="small"
                                icon={<ShieldCheckmarkRegular />}
                                disabledFocusable={!selected.includes(candidate.id) || skipFacebookForTesting || openingFacebook || running || stopRequested}
                                onClick={() => void verifyFacebook(candidate)}
                              >
                                {verifyingFacebook === candidate.id
                                  ? tr("Ouvrir la vérification", "Open verification")
                                  : tr("Vérifier", "Verify")}
                              </Button>
                            </Tooltip>
                          )
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            ))
        ) : !error && !incomplete && !stopRequested ? (
          <MessageBar intent="info">
            {tr(
              "Aucun profil social correspondant n'a été trouvé. Vous pouvez tout de même lancer la recherche publique.",
              "No matching social profiles were found. You can still run the public search."
            )}
          </MessageBar>
        ) : null}
        <div className="candidate-actions">
          {needsFacebookVerification && (
            <Text>{tr("Vérifiez les profils Facebook sélectionnés pour continuer.", "Verify the selected Facebook profiles to continue.")}</Text>
          )}
          <Checkbox
            checked={confirmed}
            onChange={(_, data) => setConfirmed(data.checked === true)}
            label={tr(
              "Je confirme que chaque profil sélectionné m'appartient.",
              "I confirm every selected profile belongs to me."
            )}
          />
          <div className="action-row">
            <Button
              appearance="primary"
              icon={<ShieldCheckmarkRegular />}
              disabled={!selected.length || !confirmed || loading || running || stopRequested || needsFacebookVerification}
              onClick={() => void runSelected()}
            >
              {running
                ? tr("Préparation des résultats", "Preparing results")
                : hasScraperSelection
                ? tr("Analyser les comptes sélectionnés", "Check selected accounts")
                : tr("Enregistrer les profils sélectionnés", "Save selected profiles")}
            </Button>
            <Button icon={<SearchRegular />} disabled={loading || running || stopRequested} onClick={() => void runPublicOnly()}>
              {tr("Recherche publique uniquement", "Public search only")}
            </Button>
          </div>
        </div>
      </main>
    </AppShell>
  );
}
