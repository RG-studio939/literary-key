package com.litkey.config;

import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/** Swagger/OpenAPI 문서 정보. /swagger-ui.html 에서 확인. */
@Configuration
public class OpenApiConfig {

    @Bean
    public OpenAPI litkeyOpenApi() {
        return new OpenAPI().info(new Info()
                .title("문학 자물쇠 API")
                .description("문학 변형 경로를 열쇠로 쓰는 파일 잠금 서비스. 잠그기·열기·수수께끼·작업 상태 조회.")
                .version("v1"));
    }
}
