<?php
/** Render a persistent warning above the page card; callers own its lifecycle. */
function renderPageWarning(string $id, string $class = '', string $title = '', bool $atomic = false): void
{
    $escape = static fn(string $value): string => htmlspecialchars($value, ENT_QUOTES, 'UTF-8');
    ?>
    <div id="<?= $escape($id) ?>"
        class="alert alert-warning page-warning <?= $escape($class) ?>"
        role="status" aria-live="polite"<?= $atomic ? ' aria-atomic="true"' : '' ?> hidden>
        <?php if ($title !== ''): ?>
            <div class="page-warning__title">
                <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
                <?= $escape($title) ?>
            </div>
        <?php endif; ?>
        <p class="page-warning__message mb-0"></p>
    </div>
    <?php
}

/** Only the public status code is readable without the daemon. */
function stationNoticeCode(string $name): string
{
    $path = '/var/lib/wsprrypi-apt-status/' . $name;
    $parent = @lstat(dirname($path));
    if (!$parent || $parent['uid'] !== 0 || ($parent['mode'] & 0170022) !== 0040000) {
        return '';
    }
    $file = @lstat($path);
    if (!$file || $file['uid'] !== 0 || $file['nlink'] !== 1 || ($file['mode'] & 0170022) !== 0100000) {
        return '';
    }
    return (string) @file_get_contents($path, false, null, 0, 32);
}

function stationWarning(): string
{
    switch (stationNoticeCode('reboot')) {
        case "module-loading-disabled\n":
            return 'reboot';
        case "provider-unverified\n":
            return 'unverified';
    }
    return stationNoticeCode('route') === "route-review\n" ? 'route' : '';
}

function renderStationRouteNotice(): void
{
    $warning = stationWarning();
    ?>
    <div id="stationWarnings"<?= $warning === '' ? ' hidden' : '' ?> role="status" aria-live="polite" aria-atomic="true">
        <section class="alert alert-warning page-warning" data-station-warning="reboot"<?= $warning === 'reboot' ? '' : ' hidden' ?>>
            <h2 class="h6">Administrator reboot required</h2>
            <p class="page-warning__message mb-0">Transmission is off because the kernel cannot load the updated RP1 driver. Ask an administrator to reboot the station with module loading enabled. Wsprry Pi will retry automatically after reboot. <a href="index.php?page=maintenance">Open Maintenance</a></p>
        </section>
        <section class="alert alert-warning page-warning" data-station-warning="unverified"<?= $warning === 'unverified' ? '' : ' hidden' ?>>
            <h2 class="h6">Check RP1 recovery</h2>
            <p class="page-warning__message mb-0">Wsprry Pi could not verify driver recovery after reboot. Ask an administrator to check the recovery service log. <a href="index.php?page=maintenance">Open Maintenance</a></p>
        </section>
    <section class="alert alert-warning page-warning" data-station-warning="route"<?= $warning === 'route' ? '' : ' hidden' ?>>
        <h2 id="stationRouteTitle" class="h6">Check the transmitter output</h2>
        <p class="page-warning__message mb-0">The driver update finished, but the previous route could not be verified. Transmission is off. <a href="index.php?page=config&amp;setup_tab=%23transmitter-hardware-pane">Review the output in Setup</a> or open <a href="index.php?page=maintenance">Maintenance</a>.</p>
    </section>
    </div>
    <?php
}
