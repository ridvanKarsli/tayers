package tr.tayers.presentation.exception;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.dao.RecoverableDataAccessException;
import org.springframework.dao.TransientDataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import tr.tayers.application.exception.ResourceNotFoundException;

/**
 * Beklenen hataları RFC 9457 "Problem Details" biçiminde, Türkçe ve iç ayrıntı sızdırmadan döndürür.
 *
 * <p>Ayrıntılar yalnızca sunucu günlüğüne yazılır; istemci SQL hatası ya da yığın izi görmez.
 * Spring'in kendi standart hataları (404, 405, 400) {@code spring.mvc.problemdetails.enabled}
 * ayarıyla aynı biçimde döner.
 */
@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger LOG = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    /**
     * Yalnızca geçici veritabanı sorunları 503'tür (istemci tekrar deneyebilir). SQL hatası ya da
     * kısıt ihlali gibi kalıcı hatalar bilinçli olarak burada YAKALANMAZ: yazılım hatasıdır ve 500
     * olarak izlenmelidir.
     */
    @ExceptionHandler({
        TransientDataAccessException.class,
        RecoverableDataAccessException.class,
        DataAccessResourceFailureException.class
    })
    ProblemDetail handleTemporaryDataAccessFailure(DataAccessException exception) {
        LOG.error("Geçici veritabanı erişim hatası", exception);
        return problem(HttpStatus.SERVICE_UNAVAILABLE, "Veri geçici olarak alınamıyor",
                "Veritabanına şu an ulaşılamıyor. Lütfen biraz sonra tekrar deneyin.");
    }

    /** İstenen il, ilçe ya da yerleşim yok: mesaj kullanıcıya yöneliktir ve iç ayrıntı içermez. */
    @ExceptionHandler(ResourceNotFoundException.class)
    ProblemDetail handleNotFound(ResourceNotFoundException exception) {
        return problem(HttpStatus.NOT_FOUND, "Bulunamadı", exception.getMessage());
    }

    @ExceptionHandler(Exception.class)
    ProblemDetail handleUnexpected(Exception exception) {
        LOG.error("Beklenmeyen hata", exception);
        return problem(HttpStatus.INTERNAL_SERVER_ERROR, "Beklenmeyen hata",
                "İsteğiniz işlenirken beklenmeyen bir hata oluştu.");
    }

    private static ProblemDetail problem(HttpStatus status, String title, String detail) {
        ProblemDetail problem = ProblemDetail.forStatusAndDetail(status, detail);
        problem.setTitle(title);
        return problem;
    }
}
