FROM rp1-package-lifecycle:current
COPY rp1-gpclk-dkms_1.1.2-1_all.deb /fixture/released.deb
RUN echo '30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6  /fixture/released.deb' | sha256sum -c - && apt-get update && apt-get install -y --no-install-recommends sudo
