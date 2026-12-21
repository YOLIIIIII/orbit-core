package com.orbitcore;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
@MapperScan("com.orbitcore.mapper")
public class OrbitCoreApplication {

    public static void main(String[] args) {
        SpringApplication.run(OrbitCoreApplication.class, args);
    }
}
