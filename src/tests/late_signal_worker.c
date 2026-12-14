// SPDX-License-Identifier: MIT
// Linux test interposer: schedule the signal worker's first instruction after
// shutdown has queued its wake. The real worker must still consume the wake.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <semaphore.h>
#include <signal.h>
#include <stdlib.h>
#include <unistd.h>

static sem_t wake_sent;
static void *(*worker_start)(void *);
static pthread_t worker;

static void *start_after_wake(void *argument)
{
    while (sem_wait(&wake_sent) != 0)
        if (errno != EINTR) abort();
    return worker_start(argument);
}

int pthread_create(pthread_t *thread, const pthread_attr_t *attributes,
                   void *(*start)(void *), void *argument)
{
    int (*real_create)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *) =
        dlsym(RTLD_NEXT, "pthread_create");
    sigset_t mask;
    if (pthread_sigmask(SIG_BLOCK, NULL, &mask) != 0) abort();
    // The application's first worker created with its handled signals blocked
    // is the synchronous signal waiter. Earlier logger and pipe workers run normally.
    if (worker_start || !sigismember(&mask, SIGUSR1) || !sigismember(&mask, SIGTERM))
        return real_create(thread, attributes, start, argument);
    if (sem_init(&wake_sent, 0, 0) != 0) abort();
    worker_start = start;
    int result = real_create(thread, attributes, start_after_wake, argument);
    if (result == 0) worker = *thread;
    return result;
}

int pthread_kill(pthread_t thread, int signal_number)
{
    int (*real_kill)(pthread_t, int) = dlsym(RTLD_NEXT, "pthread_kill");
    int result = real_kill(thread, signal_number);
    if (result == 0 && signal_number == SIGUSR1 && worker_start && pthread_equal(thread, worker)) {
        static const char message[] = "Test released late signal worker\n";
        if (write(STDERR_FILENO, message, sizeof(message) - 1) < 0 || sem_post(&wake_sent) != 0) abort();
    }
    return result;
}
