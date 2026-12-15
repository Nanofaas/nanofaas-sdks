pluginManagement {
    providers.gradleProperty("nanofaasPluginDir").orNull?.let { includeBuild(it) }
}

plugins {
    if (providers.gradleProperty("nanofaasPluginDir").isPresent) {
        id("io.github.nanofaas.build")
    }
}

rootProject.name = "nanofaas-sdks"
for (library in listOf("invocation-api", "handler-api", "logging-runtime")) {
    include(library)
    project(":$library").projectDir = file("libraries/java/$library")
}
for (sdk in listOf("java", "java-lite")) {
    include("sdk-$sdk")
    project(":sdk-$sdk").projectDir = file("sdks/$sdk")
}
