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

    const isBusy = status === "checking" || status === "updating";

    return (
        <div
            className="fixed bottom-4 right-4 z-[2000] flex max-w-[calc(100vw-2rem)] flex-col items-end gap-2"
            role="status"
            aria-live="polite"
        >
            {updateAvailable ? (
                <div className="rounded-xl border border-orange-200 bg-white p-4 shadow-lg">
                    <p className="font-semibold text-gray-800">
                        Update available
                    </p>

                    <p className="mt-1 text-sm text-gray-500">
                        A new version of TripPlanner is ready.
                    </p>

                    <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void installUpdate()}
                        className="mt-3 w-full rounded-lg bg-orange-600 px-4 py-2 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50"
                    >
                        {status === "updating"
                            ? "Installing update..."
                            : "Update now"}
                    </button>
                </div>
            ) : (
                <>
                    {status === "up-to-date" && (
                        <p className="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700 shadow-sm">
                            You're up to date.
                        </p>
                    )}

                    {status === "error" && (
                        <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 shadow-sm">
                            Unable to check for updates.
                        </p>
                    )}

                    <button
                        type="button"
                        disabled={!isRegistered || isBusy}
                        onClick={() => void checkForUpdates()}
                        className="rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-medium text-gray-700 shadow-md hover:bg-gray-50 disabled:opacity-50"
                    >
                        {status === "checking"
                            ? "Checking for updates..."
                            : "Check for updates v3"}
                    </button>
                </>
            )}
        </div>
    );
}