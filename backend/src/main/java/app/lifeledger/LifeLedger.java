package app.lifeledger;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
public class LifeLedger {
    public static void main(String[] args) {
        SpringApplication.run(LifeLedger.class, args);
    }
}
