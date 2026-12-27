<?php
// SPDX-License-Identifier: MIT
// Only the Debian web package installs the checker alongside the station.
header('Content-Type: application/json');
header('Cache-Control: no-store');
if (__DIR__ !== '/usr/share/wsprrypi/web' || !is_file('/var/lib/dpkg/info/wsprrypi-web.list')) {
    http_response_code(404);
    exit;
}
if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    http_response_code(405);
    exit;
}
$command = ['/usr/bin/timeout', '-k', '1', '12', '/usr/bin/python3', '-IB', '/usr/lib/wsprrypi/apt_status.py'];
if (($_GET['manual'] ?? '') === '1') {
    $command[] = '--manual';
}
$reply = false;
if (function_exists('proc_open')) {
    $process = proc_open($command, [['file', '/dev/null', 'r'], ['pipe', 'w'], ['file', '/dev/null', 'w']],
        $pipes, '/', ['PATH' => '/usr/bin:/bin', 'LC_ALL' => 'C.UTF-8']);
    if (is_resource($process)) {
        $output = stream_get_contents($pipes[1], 4096);
        fclose($pipes[1]);
        if (proc_close($process) === 0) {
            $reply = $output;
        }
    }
}
echo $reply ?: '{"status":"unknown"}';
