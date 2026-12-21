package com.litkey.repository;

import com.litkey.domain.LockJob;
import org.springframework.data.jpa.repository.JpaRepository;

public interface LockJobRepository extends JpaRepository<LockJob, Long> {
}
