import { useEffect, useRef, useState } from "react";
import { useRegisterSW } from "virtual:pwa-register/react";

type UpdateStatus =
    | "idle"
    | "checking"
    | "up-to-date"
    | "available"
    | "updating"
    | "error";

export function usePwaUpdate() {
    const registrationRef = useRef<ServiceWorkerRegistration | null>(null);

    const [status, setStatus] = useState<UpdateStatus>("idle");
    const [isRegistered, setIsRegistered] = useState(false);

    useEffect(() => {
        if (status !== "up-to-date") {
            return;
        }

        const timeout = window.setTimeout(() => {
            setStatus("idle");
        }, 3000);

        return () => window.clearTimeout(timeout);
    }, [status]);

    const {
        needRefresh: [needRefresh],
        updateServiceWorker
    } = useRegisterSW({
        immediate: true,

        onRegisteredSW(_swUrl, registration) {
            registrationRef.current = registration ?? null;
            setIsRegistered(Boolean(registration));
        },

        onNeedRefresh() {
            setStatus("available");
        },

        onRegisterError(error) {
            console.error("Service worker registration failed:", error);
            setStatus("error");
        }
    });

    async function checkForUpdates(): Promise<void> {
        const registration = registrationRef.current;

        if (!registration) {
            setStatus("error");
            return;
        }

        setStatus("checking");

        try {
            await registration.update();

            const installingWorker = registration.installing;

            if (installingWorker) {
                await new Promise<void>((resolve, reject) => {
                    const handleStateChange = () => {
                        if (installingWorker.state === "installed" ||
                            installingWorker.state === "activated") {
                            installingWorker.removeEventListener(
                                "statechange",
                                handleStateChange
                            );
                            resolve();
                        }

                        if (installingWorker.state === "redundant") {
                            installingWorker.removeEventListener(
                                "statechange",
                                handleStateChange
                            );
                            reject(new Error("Update installation failed."));
                        }
                    };

                    installingWorker.addEventListener(
                        "statechange",
                        handleStateChange
                    );

                    handleStateChange();
                });
            }

            setStatus(
                registration.waiting ? "available" : "up-to-date"
            );
        } catch (error) {
            console.error("Update check failed:", error);
            setStatus("error");
        }
    }

    async function installUpdate(): Promise<void> {
        setStatus("updating");

        try {
            await updateServiceWorker(true);
        } catch (error) {
            console.error("Application update failed:", error);
            setStatus("error");
        }
    }

    return {
        status,
        isRegistered,
        updateAvailable: needRefresh || status === "available",
        checkForUpdates,
        installUpdate
    };
}