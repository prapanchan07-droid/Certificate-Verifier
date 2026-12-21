import SealMark from "./components/SealMark";
import ScannerControls from "./components/ScannerControls";
import FileUploader from "./components/FileUploader";
import VerificationMetrics from "./components/VerificationMetrics";
import ImagingPipeline from "./components/ImagingPipeline";
import Dashboard from "./components/Dashboard";
import TechnicalDetailsDrawer from "./components/TechnicalDetailsDrawer";
import { useVerificationWorkbench } from "./hooks/useVerificationWorkbench";

function PlusIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 5v14M5 12h14"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export default function App() {
  const {
    scannerStatus,
    scannerProfile,
    setScannerProfile,
    connectScanner,
    disconnectScanner,
    systemHealth,
    refreshSystemHealth,
    docType,
    setDocType,
    stagedFile,
    validationError,
    selectAndVerifyFile,
    rerunStagedFile,
    resetWorkbench,
    simSteps,
    realVerification,
    results,
    isBusy,
    cancelActiveRun,
  } = useVerificationWorkbench();

  const isSimulating =
    scannerStatus === "scanning" && realVerification.status !== "running";
  const isRealLoading = realVerification.status === "running";
  const isCancelled = realVerification.status === "cancelled";

  return (
    <div className="min-h-screen bg-canvas text-ink font-body flex flex-col">
      <header className="border-b border-line bg-white">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between gap-4 flex-wrap">
          <div className="flex items-center gap-3">
            <SealMark />
            <div>
              <h1 className="font-display text-xl font-bold text-ink leading-tight">
                CertifyX
              </h1>
              <p className="text-xs text-ink-soft">
                Tamil Nadu SSLC &amp; HSC Certificate Verification
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={resetWorkbench}
            className="cursor-pointer inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-md bg-ink hover:bg-slate-800 text-white transition-colors"
          >
            <PlusIcon />
            <span>New Verification</span>
          </button>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-6 space-y-6 flex-1 w-full">
        <ScannerControls
          scannerStatus={scannerStatus}
          scannerProfile={scannerProfile}
          onProfileChange={setScannerProfile}
          onConnect={connectScanner}
          onDisconnect={disconnectScanner}
          systemHealth={systemHealth}
          onRefreshHealth={refreshSystemHealth}
          realVerification={realVerification}
        />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
          <div className="lg:col-span-1 space-y-6">
            <FileUploader
              docType={docType}
              setDocType={setDocType}
              stagedFile={stagedFile}
              validationError={validationError}
              onSelectFile={selectAndVerifyFile}
              onRerun={rerunStagedFile}
              onReset={resetWorkbench}
              onCancel={cancelActiveRun}
              isBusy={isBusy}
            />
            {results && results.final_decision !== "ERROR" && (
              <VerificationMetrics results={results} />
            )}
          </div>

          <div className="lg:col-span-2 space-y-5">
            <ImagingPipeline
              simSteps={simSteps}
              realVerification={realVerification}
            />
            <Dashboard
              results={results}
              loading={isRealLoading}
              simulating={isSimulating}
              cancelled={isCancelled}
            />
            <TechnicalDetailsDrawer
              simSteps={simSteps}
              stagedFile={stagedFile}
            />
          </div>
        </div>
      </main>

      <footer className="max-w-7xl mx-auto px-6 pb-8 pt-2 text-xs text-ink-muted w-full">
        Cross-checks certificate QR and OCR records against the issuing board. Does not replace direct board verification.
      </footer>
    </div>
  );
}
