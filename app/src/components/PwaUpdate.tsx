import { usePwaUpdate } from "../hooks/usePwaUpdate";
import { isStandalone } from "../utils/pwa";

export default function PwaUpdate() {
    const {
        status,
        isRegistered,
        updateAvailable,
        checkForUpdates,
        installUpdate
    } = usePwaUpdate();

    if (!isStandalone()) {
        return null;
    }

    const isBusy =
        status === "checking" ||
        status === "updating";

    return (
        <div className="relative flex items-center">
            <button
                type="button"
                disabled={!isRegistered || isBusy}
                onClick={() => {
                    if (updateAvailable) {
                        void installUpdate();
                    } else {
                        void checkForUpdates();
                    }
                }}
                title={
                    updateAvailable
                        ? "Install update"
                        : "Check for updates"
                }
                aria-label={
                    updateAvailable
                        ? "Install update"
                        : "Check for updates"
                }
                className={`relative flex h-10 w-10 items-center justify-center rounded-xl transition-colors disabled:opacity-50 ${
                    updateAvailable
                        ? "bg-orange-600 text-white hover:bg-orange-700"
                        : "bg-gray-100 text-gray-600 hover:bg-gray-200"
                }`}
            >
                <svg
                    xmlns="http://www.w3.org/2000/svg"
                    width="20"
                    height="20"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                    className={isBusy ? "animate-spin" : ""}
                >
                    {updateAvailable && !isBusy ? (
                        <>
                            <path d="M12 3v12" />
                            <path d="m7 10 5 5 5-5" />
                            <path d="M5 17v4h14v-4" />
                        </>
                    ) : (
                        <>
                            <path d="M20 7v5h-5" />
                            <path d="M4 17v-5h5" />
                            <path d="M6.1 8a7 7 0 0 1 11.6-2L20 12" />
                            <path d="M4 12l2.3 6A7 7 0 0 0 18 16" />
                        </>
                    )}
                </svg>

                {updateAvailable && !isBusy && (
                    <span className="absolute -right-1 -top-1 h-3 w-3 rounded-full border-2 border-white bg-green-500" />
                )}
            </button>

            <div
                role="status"
                aria-live="polite"
                className="absolute right-0 top-full mt-2 w-max max-w-[calc(100vw-2rem)]"
            >
                {status === "checking" && (
                    <p className="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-600 shadow-md">
                        Checking for updates...
                    </p>
                )}

                {status === "up-to-date" && !updateAvailable && (
                    <p className="rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-700 shadow-md">
                        You're up to date.
                    </p>
                )}

                {status === "error" && (
                    <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 shadow-md">
                        Update operation failed.
                    </p>
                )}

                {updateAvailable && !isBusy && status !== "error" && (
                    <p className="rounded-lg border border-orange-200 bg-white px-3 py-2 text-sm text-orange-700 shadow-md">
                        Update available. Tap to install.
                    </p>
                )}

                {status === "updating" && (
                    <p className="rounded-lg border border-orange-200 bg-white px-3 py-2 text-sm text-orange-700 shadow-md">
                        Installing update...
                    </p>
                )}
            </div>
        </div>
    );
}