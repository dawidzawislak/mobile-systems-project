interface StandaloneNavigator extends Navigator {
    standalone?: boolean;
}

export function isStandalone(): boolean {
    return (
        window.matchMedia("(display-mode: standalone)").matches ||
        (navigator as StandaloneNavigator).standalone === true
    );
}