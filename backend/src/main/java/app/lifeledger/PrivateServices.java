package app.lifeledger;

import java.net.URI;
import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.*;
import com.fasterxml.jackson.databind.JsonNode;
import software.amazon.awssdk.auth.credentials.*;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.s3.*;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import static app.lifeledger.Api.*;

@Component
class PrivateServices {
    final S3Client storage;final S3Presigner signer;final RestClient worker;
    final String bucket,secret,workerUrl;
    final int maxBytes;
    PrivateServices(@Value("${S3_ENDPOINT:}") String endpoint,@Value("${S3_PUBLIC_ENDPOINT:}") String publicEndpoint,
        @Value("${S3_REGION:us-east-1}") String region,@Value("${S3_ACCESS_KEY:}") String key,@Value("${S3_SECRET_KEY:}") String password,
        @Value("${S3_BUCKET:lifeledger}") String bucket,@Value("${AI_SERVICE_URL:}") String workerUrl,@Value("${INTERNAL_TOKEN:}") String secret,
        @Value("${DOCUMENT_MAX_BYTES:10485760}") int maxBytes){
        this.bucket=bucket;this.secret=secret;this.workerUrl=workerUrl;this.maxBytes=maxBytes;
        if(endpoint.isBlank()||key.isBlank()||password.isBlank()){storage=null;signer=null;}
        else{
            var credentials=StaticCredentialsProvider.create(AwsBasicCredentials.create(key,password));
            var config=S3Configuration.builder().pathStyleAccessEnabled(true).build();
            storage=S3Client.builder().endpointOverride(URI.create(endpoint)).region(Region.of(region)).credentialsProvider(credentials).serviceConfiguration(config).build();
            signer=S3Presigner.builder().endpointOverride(URI.create(publicEndpoint.isBlank()?endpoint:publicEndpoint)).region(Region.of(region)).credentialsProvider(credentials).serviceConfiguration(config).build();
        }
        var factory=new SimpleClientHttpRequestFactory();factory.setConnectTimeout(Duration.ofSeconds(3));factory.setReadTimeout(Duration.ofSeconds(60));
        worker=RestClient.builder().requestFactory(factory).build();
    }
    void requireStorage(){if(storage==null)throw new Failure(503,"SERVICE_UNAVAILABLE","Private document storage is not configured.");}
    boolean workerReady(){return !workerUrl.isBlank()&&secret.length()>=32;}
    JsonNode call(String path,MediaType mime,Object body){
        if(!workerReady())throw new Failure(503,"SERVICE_UNAVAILABLE","The private AI service is disabled.");
        try{return worker.post().uri(workerUrl+path).header("Authorization","Bearer "+secret).contentType(mime).body(body).retrieve().body(JsonNode.class);}
        catch(HttpClientErrorException e){
            int status=e.getStatusCode().value();
            if(path.equals("/internal/extract")&&(status==422||status==413))
                throw new Failure(422,"UNREADABLE_DOCUMENT","The document could not be read. Check the file or upload another copy.");
            throw new Failure(503,"SERVICE_UNAVAILABLE","The configured local provider could not process this request.");
        }
        catch(RestClientException e){throw new Failure(503,"SERVICE_UNAVAILABLE","The configured local provider could not process this request.");}
    }
}
