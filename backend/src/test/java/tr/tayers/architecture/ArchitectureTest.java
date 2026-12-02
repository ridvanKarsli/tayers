package tr.tayers.architecture;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;
import static com.tngtech.archunit.library.Architectures.layeredArchitecture;

import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.stereotype.Repository;
import org.springframework.stereotype.Service;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/**
 * Clean Architecture kurallarının otomatik denetimi.
 *
 * <p>Bağımlılık yalnızca içeri akar: presentation → application → domain ← infrastructure. Bir kural
 * bozulursa test, hangi sınıfın hangi bağımlılığı eklediğini adıyla söyler.
 */
class ArchitectureTest {

    private static final String DOMAIN = "tr.tayers.domain..";
    private static final String APPLICATION = "tr.tayers.application..";
    private static final String INFRASTRUCTURE = "tr.tayers.infrastructure..";
    private static final String PRESENTATION = "tr.tayers.presentation..";

    private static JavaClasses productionClasses;

    @BeforeAll
    static void importClasses() {
        productionClasses = new ClassFileImporter()
                .withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS)
                .importPackages("tr.tayers");
    }

    @Test
    void layersDependOnlyInwards() {
        layeredArchitecture()
                .consideringOnlyDependenciesInLayers()
                .layer("Presentation").definedBy(PRESENTATION)
                .layer("Application").definedBy(APPLICATION)
                .layer("Domain").definedBy(DOMAIN)
                .layer("Infrastructure").definedBy(INFRASTRUCTURE)
                .whereLayer("Presentation").mayNotBeAccessedByAnyLayer()
                .whereLayer("Infrastructure").mayNotBeAccessedByAnyLayer()
                .whereLayer("Application").mayOnlyBeAccessedByLayers("Presentation")
                .whereLayer("Domain").mayOnlyBeAccessedByLayers("Application", "Infrastructure")
                .because("sunum yalnızca servisleri ve DTO'ları, altyapı yalnızca domain arayüzlerini bilir")
                .check(productionClasses);
    }

    @Test
    void domainIsFreeOfFrameworks() {
        classes().that().resideInAPackage(DOMAIN)
                .should().onlyDependOnClassesThat().resideInAnyPackage("java..", DOMAIN)
                .because("domain iş kurallarıdır; Spring, JDBC ve HTTP bilmez")
                .check(productionClasses);
    }

    @Test
    void applicationUsesOnlySpringStereotypesAndTransactions() {
        classes().that().resideInAPackage(APPLICATION)
                .should().onlyDependOnClassesThat().resideInAnyPackage(
                        "java..", DOMAIN, APPLICATION,
                        "org.springframework.stereotype..", "org.springframework.transaction.annotation..")
                .because("kullanım senaryoları web, JDBC ve veritabanı ayrıntısı bilmez")
                .check(productionClasses);
    }

    @Test
    void domainRepositoriesAreInterfaces() {
        classes().that().resideInAPackage("tr.tayers.domain.repository..")
                .should().beInterfaces()
                .andShould().haveSimpleNameEndingWith("Repository")
                .because("depo sözleşmesi domain'de, uygulaması altyapıdadır (Dependency Inversion)")
                .check(productionClasses);
    }

    @Test
    void repositoryImplementationsLiveInInfrastructurePersistence() {
        classes().that().areAnnotatedWith(Repository.class)
                .should().resideInAPackage("tr.tayers.infrastructure.persistence..")
                .andShould().haveSimpleNameEndingWith("Repository")
                .check(productionClasses);
    }

    @Test
    void servicesLiveInApplicationService() {
        classes().that().areAnnotatedWith(Service.class)
                .should().resideInAPackage("tr.tayers.application.service..")
                .andShould().haveSimpleNameEndingWith("ServiceImpl")
                .check(productionClasses);
    }

    @Test
    void controllersLiveInPresentationController() {
        classes().that().areAnnotatedWith(RestController.class)
                .should().resideInAPackage("tr.tayers.presentation.controller..")
                .andShould().haveSimpleNameEndingWith("Controller")
                .check(productionClasses);
        classes().that().areAnnotatedWith(RestControllerAdvice.class)
                .should().resideInAPackage("tr.tayers.presentation.exception..")
                .check(productionClasses);
    }

    @Test
    void controllersDependOnServiceInterfacesNotImplementations() {
        noClasses().that().resideInAPackage(PRESENTATION)
                .should().dependOnClassesThat().haveSimpleNameEndingWith("ServiceImpl")
                .because("controller somut servisi değil, servis arayüzünü bilmelidir")
                .check(productionClasses);
    }
}
