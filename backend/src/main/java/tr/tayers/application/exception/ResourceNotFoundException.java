package tr.tayers.application.exception;

/** İstenen kaynak (il, ilçe, yerleşim) yok. Mesaj kullanıcıya gösterilebilir, Türkçedir. */
public class ResourceNotFoundException extends RuntimeException {

    private static final long serialVersionUID = 1L;

    public ResourceNotFoundException(String message) {
        super(message);
    }
}
