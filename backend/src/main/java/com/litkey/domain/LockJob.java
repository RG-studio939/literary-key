package com.litkey.domain;

import jakarta.persistence.*;
import java.time.LocalDateTime;

/**
 * 잠금 작업 한 건. 생성은 시간이 걸려서, 요청하면 이 작업을 만들고 비동기로 채운다.
 * key 는 결과를 한 번 받아가면 지운다 (키를 가진 사람만 열 수 있다는 설계를 흉내).
 */
@Entity
public class LockJob {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Enumerated(EnumType.STRING)
    private JobStatus status = JobStatus.PENDING;

    private String mode;

    @Column(columnDefinition = "TEXT")
    private String publicSentence;   // 공개 문장(수수께끼)

    private double bits;

    @Lob
    private String lockedB64;        // 잠긴 파일 (base64). 받아가면 비운다.

    private String keyOnce;          // 키. 한 번 받아가면 비운다.

    @Column(columnDefinition = "TEXT")
    private String errorMessage;

    private LocalDateTime createdAt = LocalDateTime.now();
    private LocalDateTime updatedAt = LocalDateTime.now();

    protected LockJob() {}

    public LockJob(String mode) {
        this.mode = mode;
    }

    public void markDone(String publicSentence, double bits, String lockedB64, String keyOnce) {
        this.status = JobStatus.DONE;
        this.publicSentence = publicSentence;
        this.bits = bits;
        this.lockedB64 = lockedB64;
        this.keyOnce = keyOnce;
        this.updatedAt = LocalDateTime.now();
    }

    public void markFailed(String errorMessage) {
        this.status = JobStatus.FAILED;
        this.errorMessage = errorMessage;
        this.updatedAt = LocalDateTime.now();
    }

    /** 결과를 한 번 넘겨주고, 키와 잠긴 파일을 지운다. */
    public void clearSecrets() {
        this.keyOnce = null;
        this.lockedB64 = null;
        this.updatedAt = LocalDateTime.now();
    }

    public Long getId() { return id; }
    public JobStatus getStatus() { return status; }
    public String getMode() { return mode; }
    public String getPublicSentence() { return publicSentence; }
    public double getBits() { return bits; }
    public String getLockedB64() { return lockedB64; }
    public String getKeyOnce() { return keyOnce; }
    public String getErrorMessage() { return errorMessage; }
    public LocalDateTime getCreatedAt() { return createdAt; }
}
