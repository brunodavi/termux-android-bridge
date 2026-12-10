/*
 * termux-android-bridge - persistent Java reflection server.
 *
 * This class is intentionally self contained: it has no third-party Java
 * dependencies and only needs android.jar at compile time. Protocol output is
 * written exclusively to stdout; all diagnostics go to stderr.
 */

import android.os.Looper;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.reflect.Array;
import java.lang.reflect.Constructor;
import java.lang.reflect.Executable;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class Repl {
    /* Java objects stay alive here; Python only sees integer references. */
    private final Map<Integer, Object> objects = new LinkedHashMap<Integer, Object>();
    private int nextRef = 1;
    private boolean shutdownRequested = false;

    public static void main(String[] args) {
        System.err.println("termux-android-bridge: Java REPL starting");
        initAndroidContext();
        new Repl().run();
        System.err.println("termux-android-bridge: Java REPL stopped");
    }

    /*
     * Experimental context initialization. app_process does not start a normal
     * Android application, so a system context is created through ActivityThread
     * reflection when possible. This is not an application context.
     */
    private static void initAndroidContext() {
        try {
            Looper.prepareMainLooper();
            System.err.println("termux-android-bridge: main Looper prepared");
        } catch (Throwable t) {
            System.err.println("termux-android-bridge: main Looper already prepared or unavailable: " + t);
        }
        try {
            Class<?> activityThread = Class.forName("android.app.ActivityThread");
            Method systemMain = activityThread.getDeclaredMethod("systemMain");
            systemMain.setAccessible(true);
            Object thread = systemMain.invoke(null);

            Method getSystemContext = activityThread.getDeclaredMethod("getSystemContext");
            getSystemContext.setAccessible(true);
            Object context = getSystemContext.invoke(thread);
            System.err.println("termux-android-bridge: system context: "
                    + (context == null ? "null" : context.getClass().getName()));
        } catch (Throwable t) {
            System.err.println("termux-android-bridge: system context unavailable: " + t);
            printStackTrace(t);
        }
    }

    private void run() {
        BufferedReader in = new BufferedReader(
                new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        try {
            while (!shutdownRequested && (line = in.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) {
                    continue;
                }
                Object id = null;
                Map<String, Object> response = new LinkedHashMap<String, Object>();
                try {
                    Object parsed = Json.parse(line);
                    if (!(parsed instanceof Map)) {
                        throw new ReplError("bad_request", "Request must be a JSON object");
                    }
                    Map<?, ?> raw = (Map<?, ?>) parsed;
                    id = raw.get("id");
                    if (id == null) {
                        throw new ReplError("bad_request", "Missing 'id' in request");
                    }
                    Object opValue = raw.get("op");
                    if (!(opValue instanceof String)) {
                        throw new ReplError("bad_request", "Missing or invalid 'op' in request");
                    }
                    @SuppressWarnings("unchecked")
                    Map<String, Object> request = (Map<String, Object>) parsed;
                    Object result = dispatch((String) opValue, request);
                    response.put("ok", Boolean.TRUE);
                    if (result != null) {
                        response.put("result", result);
                    }
                } catch (Throwable t) {
                    response.put("ok", Boolean.FALSE);
                    response.put("error", errorMap(t));
                    System.err.println("termux-android-bridge: request failed: " + t);
                    printStackTrace(t);
                }
                Map<String, Object> ordered = new LinkedHashMap<String, Object>();
                ordered.put("id", id);
                ordered.putAll(response);
                System.out.println(Json.stringify(ordered));
                System.out.flush();
            }
        } catch (Throwable t) {
            System.err.println("termux-android-bridge: fatal input error: " + t);
            printStackTrace(t);
        }
    }

    private Object dispatch(String op, Map<String, Object> request) {
        if ("ping".equals(op)) {
            Map<String, Object> result = new LinkedHashMap<String, Object>();
            result.put("pong", Boolean.TRUE);
            return result;
        }
        if ("class".equals(op)) {
            String name = stringArg(request, "name");
            try {
                return classDescriptor(Class.forName(name));
            } catch (ReplError e) {
                throw e;
            } catch (Throwable t) {
                throw new ReplError("class_not_found", "Class not found: " + name + " (" + t + ")");
            }
        }
        if ("construct".equals(op)) {
            Class<?> cls = classArg(request);
            List<Object> args = decodeArgs(request);
            List<Executable> choices = new ArrayList<Executable>();
            for (Constructor<?> c : cls.getDeclaredConstructors()) {
                choices.add(c);
            }
            Executable chosen = resolve(choices, args, "constructor", cls.getName());
            Object instance = invoke(chosen, null, args);
            return encodeValue(instance);
        }
        if ("call".equals(op)) {
            Object target = lookup(objectArg(request, "ref"));
            String name = stringArg(request, "method");
            List<Object> args = decodeArgs(request);
            List<Executable> choices = findMethods(target.getClass(), name, false);
            Executable chosen = resolve(choices, args, "method", name);
            return encodeValue(invoke(chosen, target, args));
        }
        if ("static_call".equals(op)) {
            Class<?> cls = classArg(request);
            String name = stringArg(request, "method");
            List<Object> args = decodeArgs(request);
            List<Executable> choices = findMethods(cls, name, true);
            Executable chosen = resolve(choices, args, "static method", name);
            return encodeValue(invoke(chosen, null, args));
        }
        if ("get_field".equals(op)) {
            Object target = fieldTarget(request);
            Field field = findField(target instanceof Class ? (Class<?>) target : target.getClass(),
                    stringArg(request, "field"));
            try {
                makeAccessible(field);
                Object owner = Modifier.isStatic(field.getModifiers()) ? null : target;
                return encodeValue(field.get(owner));
            } catch (ReplError e) {
                throw e;
            } catch (Throwable t) {
                throw new ReplError("field_error", "Cannot read field: " + t);
            }
        }
        if ("set_field".equals(op)) {
            Object target = fieldTarget(request);
            Field field = findField(target instanceof Class ? (Class<?>) target : target.getClass(),
                    stringArg(request, "field"));
            Object value = coerce(decodeValue(request.get("value")), field.getType());
            try {
                makeAccessible(field);
                Object owner = Modifier.isStatic(field.getModifiers()) ? null : target;
                field.set(owner, value);
            } catch (ReplError e) {
                throw e;
            } catch (Throwable t) {
                throw new ReplError("field_error", "Cannot write field: " + t);
            }
            Map<String, Object> result = new LinkedHashMap<String, Object>();
            result.put("set", field.getName());
            return result;
        }
        if ("describe".equals(op)) {
            Object target = lookup(objectArg(request, "ref"));
            return describe(target instanceof Class ? (Class<?>) target : target.getClass());
        }
        if ("to_string".equals(op)) {
            Object target = lookup(objectArg(request, "ref"));
            return String.valueOf(target);
        }
        if ("release".equals(op)) {
            int ref = objectArg(request, "ref");
            if (!objects.containsKey(ref)) {
                throw new ReplError("invalid_ref", "Reference " + ref + " is not registered");
            }
            objects.remove(ref);
            Map<String, Object> result = new LinkedHashMap<String, Object>();
            result.put("released", Integer.valueOf(ref));
            return result;
        }
        if ("shutdown".equals(op)) {
            shutdownRequested = true;
            Map<String, Object> result = new LinkedHashMap<String, Object>();
            result.put("shutdown", Boolean.TRUE);
            return result;
        }
        throw new ReplError("unknown_op", "Unknown operation: " + op);
    }

    /* ------------------------------------------------------------------ */
    /* Registry and value conversion                                       */
    /* ------------------------------------------------------------------ */

    private int register(Object value) {
        if (value == null) {
            throw new ReplError("bad_value", "Cannot register null");
        }
        int ref = nextRef++;
        objects.put(Integer.valueOf(ref), value);
        return ref;
    }

    private Object lookup(int ref) {
        Object value = objects.get(Integer.valueOf(ref));
        if (value == null) {
            throw new ReplError("invalid_ref", "Reference " + ref + " is not registered");
        }
        return value;
    }

    private int refOf(Object value) {
        for (Map.Entry<Integer, Object> entry : objects.entrySet()) {
            if (entry.getValue() == value) {
                return entry.getKey().intValue();
            }
        }
        return register(value);
    }

    private Map<String, Object> classDescriptor(Class<?> cls) {
        Map<String, Object> result = new LinkedHashMap<String, Object>();
        result.put("type", "class");
        result.put("ref", Integer.valueOf(register(cls)));
        result.put("class", cls.getName());
        return result;
    }

    private Map<String, Object> objectDescriptor(Object value) {
        Map<String, Object> result = new LinkedHashMap<String, Object>();
        result.put("type", "object");
        result.put("ref", Integer.valueOf(refOf(value)));
        result.put("class", value.getClass().getName());
        return result;
    }

    /* Never serialize a whole Java object: keep it in the registry. */
    private Object encodeValue(Object value) {
        if (value == null || value instanceof Boolean || value instanceof String) {
            return value;
        }
        if (value instanceof Byte || value instanceof Short || value instanceof Integer) {
            return Long.valueOf(((Number) value).longValue());
        }
        if (value instanceof Long) {
            return value;
        }
        if (value instanceof Float || value instanceof Double) {
            return Double.valueOf(((Number) value).doubleValue());
        }
        if (value instanceof Character) {
            return value.toString();
        }
        if (value instanceof Class) {
            return classDescriptor((Class<?>) value);
        }
        if (value.getClass().isArray()) {
            int length = Array.getLength(value);
            List<Object> result = new ArrayList<Object>(length);
            for (int i = 0; i < length; i++) {
                result.add(encodeValue(Array.get(value, i)));
            }
            return result;
        }
        if (value instanceof Iterable) {
            List<Object> result = new ArrayList<Object>();
            for (Object item : (Iterable<?>) value) {
                result.add(encodeValue(item));
            }
            return result;
        }
        if (value instanceof Map) {
            Map<String, Object> result = new LinkedHashMap<String, Object>();
            for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet()) {
                result.put(String.valueOf(entry.getKey()), encodeValue(entry.getValue()));
            }
            return result;
        }
        return objectDescriptor(value);
    }

    private Object decodeValue(Object value) {
        if (value == null || value instanceof String || value instanceof Boolean
                || value instanceof Number) {
            return value;
        }
        if (value instanceof Map) {
            Map<?, ?> map = (Map<?, ?>) value;
            Object ref = map.get("ref");
            if (ref instanceof Number) {
                return lookup(((Number) ref).intValue());
            }
            Map<String, Object> result = new LinkedHashMap<String, Object>();
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                result.put(String.valueOf(entry.getKey()), decodeValue(entry.getValue()));
            }
            return result;
        }
        if (value instanceof List) {
            List<Object> result = new ArrayList<Object>();
            for (Object item : (List<?>) value) {
                result.add(decodeValue(item));
            }
            return result;
        }
        throw new ReplError("bad_value", "Unsupported JSON value: " + value.getClass().getName());
    }

    /* ------------------------------------------------------------------ */
    /* Reflection helpers                                                  */
    /* ------------------------------------------------------------------ */

    private String stringArg(Map<String, Object> request, String key) {
        Object value = request.get(key);
        if (!(value instanceof String)) {
            throw new ReplError("bad_request", "Missing or invalid '" + key + "' in request");
        }
        return (String) value;
    }

    private int objectArg(Map<String, Object> request, String key) {
        Object value = request.get(key);
        if (value instanceof Number) {
            return ((Number) value).intValue();
        }
        if (value instanceof Map && ((Map<?, ?>) value).get("ref") instanceof Number) {
            return ((Number) ((Map<?, ?>) value).get("ref")).intValue();
        }
        throw new ReplError("bad_request", "Missing or invalid '" + key + "' in request");
    }

    private Object fieldTarget(Map<String, Object> request) {
        Object ref = request.get("ref");
        if (ref != null) {
            return lookup(objectArg(request, "ref"));
        }
        return classArg(request);
    }

    private Class<?> classArg(Map<String, Object> request) {
        Object value = request.get("class");
        if (value instanceof Number) {
            Object resolved = lookup(((Number) value).intValue());
            if (!(resolved instanceof Class)) {
                throw new ReplError("bad_request", "Reference does not point to a Class");
            }
            return (Class<?>) resolved;
        }
        if (value instanceof Map && ((Map<?, ?>) value).get("ref") instanceof Number) {
            return classArgRef((Map<?, ?>) value);
        }
        if (value instanceof String) {
            try {
                return Class.forName((String) value);
            } catch (Throwable t) {
                throw new ReplError("class_not_found", "Class not found: " + value);
            }
        }
        throw new ReplError("bad_request", "Missing or invalid 'class' in request");
    }

    private Class<?> classArgRef(Map<?, ?> descriptor) {
        Object resolved = lookup(((Number) descriptor.get("ref")).intValue());
        if (!(resolved instanceof Class)) {
            throw new ReplError("bad_request", "Reference does not point to a Class");
        }
        return (Class<?>) resolved;
    }

    private List<Object> decodeArgs(Map<String, Object> request) {
        Object value = request.get("args");
        if (value == null) {
            return new ArrayList<Object>();
        }
        if (!(value instanceof List)) {
            throw new ReplError("bad_request", "'args' must be a JSON array");
        }
        List<Object> result = new ArrayList<Object>();
        for (Object item : (List<?>) value) {
            result.add(decodeValue(item));
        }
        return result;
    }

    private List<Executable> findMethods(Class<?> cls, String name, boolean staticOnly) {
        Set<String> seen = new LinkedHashSet<String>();
        List<Executable> result = new ArrayList<Executable>();
        Class<?> current = cls;
        while (current != null) {
            Method[] methods = current.getDeclaredMethods();
            for (Method method : methods) {
                if (!method.getName().equals(name) || method.isBridge() || method.isSynthetic()) {
                    continue;
                }
                if (staticOnly != Modifier.isStatic(method.getModifiers())) {
                    continue;
                }
                String signature = signature(method.getParameterTypes());
                if (seen.add(signature)) {
                    result.add(method);
                }
            }
            current = current.getSuperclass();
        }
        return result;
    }

    private Field findField(Class<?> cls, String name) {
        Class<?> current = cls;
        while (current != null) {
            try {
                return current.getDeclaredField(name);
            } catch (NoSuchFieldException ignored) {
                current = current.getSuperclass();
            }
        }
        try {
            return cls.getField(name);
        } catch (NoSuchFieldException e) {
            throw new ReplError("no_such_field", "Field not found: " + name + " in " + cls.getName());
        }
    }

    private void makeAccessible(java.lang.reflect.AccessibleObject member) {
        try {
            member.setAccessible(true);
        } catch (Throwable ignored) {
            /* Public members work without this on recent Android versions. */
        }
    }

    private Object invoke(Executable executable, Object target, List<Object> args) {
        try {
            makeAccessible(executable);
            Object[] converted = coerceArgs(executable, args);
            if (executable instanceof Method) {
                return ((Method) executable).invoke(target, converted);
            }
            return ((Constructor<?>) executable).newInstance(converted);
        } catch (InvocationTargetException e) {
            throw unwrapped(e);
        } catch (ReplError e) {
            throw e;
        } catch (Throwable t) {
            throw new ReplError("invoke_failed", "Cannot invoke " + executable + ": " + t);
        }
    }

    /*
     * Deliberately small overload resolution: parameter count plus a coarse
     * compatibility score. Ambiguity is reported with candidate signatures
     * instead of guessing.
     */
    private Executable resolve(Collection<Executable> choices, List<Object> args,
                               String kind, String name) {
        List<Executable> viable = new ArrayList<Executable>();
        int bestScore = Integer.MAX_VALUE;
        for (Executable candidate : choices) {
            Class<?>[] params = candidate.getParameterTypes();
            if (params.length != args.size()) {
                continue;
            }
            int score = score(params, args);
            if (score >= 100) {
                continue;
            }
            if (score < bestScore) {
                bestScore = score;
                viable.clear();
                viable.add(candidate);
            } else if (score == bestScore) {
                viable.add(candidate);
            }
        }
        if (viable.isEmpty()) {
            List<String> candidates = new ArrayList<String>();
            for (Executable candidate : choices) {
                candidates.add(signature(candidate.getParameterTypes()));
            }
            throw new ReplError("no_matching_overload", "No matching " + kind + " " + name
                    + " for " + args.size() + " argument(s). Candidates: " + candidates);
        }
        if (viable.size() > 1) {
            List<String> candidates = new ArrayList<String>();
            for (Executable candidate : viable) {
                candidates.add(signature(candidate.getParameterTypes()));
            }
            throw new ReplError("ambiguous_overload", "Ambiguous " + kind + " " + name
                    + ". Candidates: " + candidates);
        }
        return viable.get(0);
    }

    private int score(Class<?>[] params, List<Object> args) {
        int total = 0;
        for (int i = 0; i < params.length; i++) {
            total += scoreValue(params[i], args.get(i));
        }
        return total;
    }

    private int scoreValue(Class<?> param, Object value) {
        if (value == null) {
            return param.isPrimitive() ? 100 : 0;
        }
        if (param.isArray()) {
            return value instanceof List || value.getClass().isArray() ? 2 : 100;
        }
        if (param == boolean.class || param == Boolean.class) {
            return value instanceof Boolean ? 0 : 100;
        }
        if (param == String.class || param == CharSequence.class) {
            return value instanceof String ? (param == String.class ? 0 : 2) : 100;
        }
        if (param == char.class || param == Character.class) {
            return value instanceof String && ((String) value).length() == 1 ? 2 : 100;
        }
        if (value instanceof Number) {
            double number = ((Number) value).doubleValue();
            if (param == int.class || param == Integer.class) {
                return number == Math.rint(number) && number >= Integer.MIN_VALUE
                        && number <= Integer.MAX_VALUE ? (param == int.class ? 0 : 1) : 100;
            }
            if (param == long.class || param == Long.class) {
                return number == Math.rint(number) ? (param == long.class ? 1 : 2) : 100;
            }
            if (param == float.class || param == Float.class) {
                return param == float.class ? 1 : 2;
            }
            if (param == double.class || param == Double.class) {
                return param == double.class ? 2 : 3;
            }
            if (param == short.class || param == Short.class
                    || param == byte.class || param == Byte.class) {
                return 4;
            }
        }
        if (param == Object.class) {
            return 8;
        }
        if (param == Class.class && value instanceof Class) {
            return 0;
        }
        if (param.isInstance(value)) {
            return value.getClass() == param ? 0 : 3;
        }
        return 100;
    }

    private Object[] coerceArgs(Executable executable, List<Object> args) {
        Class<?>[] params = executable.getParameterTypes();
        Object[] result = new Object[params.length];
        for (int i = 0; i < params.length; i++) {
            result[i] = coerce(args.get(i), params[i]);
        }
        return result;
    }

    private Object coerce(Object value, Class<?> param) {
        if (value == null) {
            if (param.isPrimitive()) {
                throw new ReplError("argument_type", "null is not valid for primitive " + param.getName());
            }
            return null;
        }
        if (param.isArray()) {
            List<Object> values = toList(value);
            Class<?> component = param.getComponentType();
            Object array = Array.newInstance(component, values.size());
            for (int i = 0; i < values.size(); i++) {
                Array.set(array, i, coerce(values.get(i), component));
            }
            return array;
        }
        if ((param == int.class || param == Integer.class) && value instanceof Number) {
            return Integer.valueOf(((Number) value).intValue());
        }
        if ((param == long.class || param == Long.class) && value instanceof Number) {
            return Long.valueOf(((Number) value).longValue());
        }
        if ((param == float.class || param == Float.class) && value instanceof Number) {
            return Float.valueOf(((Number) value).floatValue());
        }
        if ((param == double.class || param == Double.class) && value instanceof Number) {
            return Double.valueOf(((Number) value).doubleValue());
        }
        if ((param == short.class || param == Short.class) && value instanceof Number) {
            return Short.valueOf(((Number) value).shortValue());
        }
        if ((param == byte.class || param == Byte.class) && value instanceof Number) {
            return Byte.valueOf(((Number) value).byteValue());
        }
        if ((param == boolean.class || param == Boolean.class) && value instanceof Boolean) {
            return value;
        }
        if ((param == char.class || param == Character.class) && value instanceof String
                && ((String) value).length() == 1) {
            return Character.valueOf(((String) value).charAt(0));
        }
        if ((param == String.class || param == CharSequence.class) && value instanceof String) {
            return value;
        }
        if (param.isInstance(value)) {
            return value;
        }
        throw new ReplError("argument_type", "Cannot convert " + value.getClass().getName()
                + " to " + param.getName());
    }

    private List<Object> toList(Object value) {
        if (value instanceof List) {
            return castList((List<?>) value);
        }
        if (value.getClass().isArray()) {
            int length = Array.getLength(value);
            List<Object> result = new ArrayList<Object>(length);
            for (int i = 0; i < length; i++) {
                result.add(Array.get(value, i));
            }
            return result;
        }
        throw new ReplError("argument_type", "Expected an array or list, got "
                + value.getClass().getName());
    }

    private List<Object> castList(List<?> values) {
        List<Object> result = new ArrayList<Object>(values.size());
        result.addAll(values);
        return result;
    }

    private String signature(Class<?>[] params) {
        StringBuilder builder = new StringBuilder();
        builder.append("(");
        for (int i = 0; i < params.length; i++) {
            if (i > 0) {
                builder.append(", ");
            }
            builder.append(params[i].getSimpleName());
        }
        builder.append(")");
        return builder.toString();
    }

    private Map<String, Object> describe(Class<?> cls) {
        Map<String, Object> result = new LinkedHashMap<String, Object>();
        result.put("class", cls.getName());
        result.put("super", cls.getSuperclass() == null ? null : cls.getSuperclass().getName());

        Set<String> fieldNames = new LinkedHashSet<String>();
        List<String> fields = new ArrayList<String>();
        for (Field field : allFields(cls)) {
            fieldNames.add(field.getName());
            fields.add(Modifier.toString(field.getModifiers()) + " " + field.getType().getName()
                    + " " + field.getName());
        }

        Set<String> methodNames = new LinkedHashSet<String>();
        List<String> methods = new ArrayList<String>();
        for (Method method : allMethods(cls)) {
            methodNames.add(method.getName());
            methods.add(Modifier.toString(method.getModifiers()) + " " + method.getReturnType().getSimpleName()
                    + " " + method.getName() + signature(method.getParameterTypes()));
        }

        List<String> constructors = new ArrayList<String>();
        for (Constructor<?> constructor : cls.getDeclaredConstructors()) {
            constructors.add(Modifier.toString(constructor.getModifiers()) + " "
                    + cls.getSimpleName() + signature(constructor.getParameterTypes()));
        }

        result.put("fieldNames", new ArrayList<String>(fieldNames));
        result.put("fields", fields);
        result.put("methodNames", new ArrayList<String>(methodNames));
        result.put("methods", methods);
        result.put("constructors", constructors);
        return result;
    }

    private Collection<Field> allFields(Class<?> cls) {
        Set<String> seen = new LinkedHashSet<String>();
        List<Field> result = new ArrayList<Field>();
        Class<?> current = cls;
        while (current != null) {
            for (Field field : current.getDeclaredFields()) {
                String key = field.getName() + ":" + field.getType().getName();
                if (seen.add(key)) {
                    result.add(field);
                }
            }
            current = current.getSuperclass();
        }
        return result;
    }

    private Collection<Method> allMethods(Class<?> cls) {
        Set<String> seen = new LinkedHashSet<String>();
        List<Method> result = new ArrayList<Method>();
        Class<?> current = cls;
        while (current != null) {
            for (Method method : current.getDeclaredMethods()) {
                if (method.isBridge() || method.isSynthetic()) {
                    continue;
                }
                String key = method.getName() + signature(method.getParameterTypes());
                if (seen.add(key)) {
                    result.add(method);
                }
            }
            current = current.getSuperclass();
        }
        for (Method method : cls.getMethods()) {
            String key = method.getName() + signature(method.getParameterTypes());
            if (seen.add(key)) {
                result.add(method);
            }
        }
        return result;
    }

    /* ------------------------------------------------------------------ */
    /* Errors                                                              */
    /* ------------------------------------------------------------------ */

    private static final class ReplError extends RuntimeException {
        private static final long serialVersionUID = 1L;
        final String type;
        final String javaClass;

        ReplError(String type, String message) {
            this(type, message, null);
        }

        ReplError(String type, String message, String javaClass) {
            super(message);
            this.type = type;
            this.javaClass = javaClass;
        }
    }

    private static ReplError unwrapped(InvocationTargetException e) {
        Throwable cause = e.getCause() == null ? e : e.getCause();
        String message = cause.getMessage() == null ? cause.toString() : cause.getMessage();
        return new ReplError("java_exception", message, cause.getClass().getName());
    }

    private Map<String, Object> errorMap(Throwable thrown) {
        Throwable error = thrown instanceof InvocationTargetException
                ? unwrapped((InvocationTargetException) thrown) : thrown;
        Map<String, Object> result = new LinkedHashMap<String, Object>();
        result.put("type", error instanceof ReplError ? ((ReplError) error).type : "java_exception");
        String javaClass = error instanceof ReplError && ((ReplError) error).javaClass != null
                ? ((ReplError) error).javaClass : error.getClass().getName();
        result.put("java_class", javaClass);
        String message = error.getMessage();
        result.put("message", message == null ? error.toString() : message);
        StackTraceElement[] trace = error.getStackTrace();
        if (trace.length > 0) {
            result.put("at", trace[0].toString());
        }
        return result;
    }

    private static void printStackTrace(Throwable t) {
        t.printStackTrace(System.err);
        System.err.flush();
    }

    /* ------------------------------------------------------------------ */
    /* Minimal JSON reader/writer (android.jar has no usable JSON library) */
    /* ------------------------------------------------------------------ */

    static final class Json {
        private Json() {
        }

        static Object parse(String text) {
            Parser parser = new Parser(text);
            Object value = parser.value();
            parser.whitespace();
            if (!parser.atEnd()) {
                throw new ReplError("bad_json", "Unexpected trailing data in JSON input");
            }
            return value;
        }

        static String stringify(Object value) {
            StringBuilder builder = new StringBuilder();
            write(value, builder);
            return builder.toString();
        }

        private static void write(Object value, StringBuilder out) {
            if (value == null) {
                out.append("null");
            } else if (value instanceof Boolean) {
                out.append(((Boolean) value).booleanValue() ? "true" : "false");
            } else if (value instanceof Number) {
                out.append(value.toString());
            } else if (value instanceof String) {
                writeString((String) value, out);
            } else if (value instanceof Map) {
                out.append('{');
                boolean first = true;
                for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet()) {
                    if (!first) {
                        out.append(',');
                    }
                    first = false;
                    writeString(String.valueOf(entry.getKey()), out);
                    out.append(':');
                    write(entry.getValue(), out);
                }
                out.append('}');
            } else if (value instanceof Iterable) {
                out.append('[');
                boolean first = true;
                for (Object item : (Iterable<?>) value) {
                    if (!first) {
                        out.append(',');
                    }
                    first = false;
                    write(item, out);
                }
                out.append(']');
            } else if (value.getClass().isArray()) {
                out.append('[');
                int length = Array.getLength(value);
                for (int i = 0; i < length; i++) {
                    if (i > 0) {
                        out.append(',');
                    }
                    write(Array.get(value, i), out);
                }
                out.append(']');
            } else {
                writeString(String.valueOf(value), out);
            }
        }

        private static void writeString(String text, StringBuilder out) {
            out.append('"');
            for (int i = 0; i < text.length(); i++) {
                char c = text.charAt(i);
                switch (c) {
                    case '"': out.append("\\\""); break;
                    case '\\': out.append("\\\\"); break;
                    case '\b': out.append("\\b"); break;
                    case '\f': out.append("\\f"); break;
                    case '\n': out.append("\\n"); break;
                    case '\r': out.append("\\r"); break;
                    case '\t': out.append("\\t"); break;
                    default:
                        if (c < 0x20) {
                            out.append(String.format("\\u%04x", Integer.valueOf(c)));
                        } else {
                            out.append(c);
                        }
                }
            }
            out.append('"');
        }

        private static final class Parser {
            private final String text;
            private int position;

            Parser(String text) {
                this.text = text;
            }

            boolean atEnd() {
                return position >= text.length();
            }

            void whitespace() {
                while (!atEnd()) {
                    char c = text.charAt(position);
                    if (c == ' ' || c == '\n' || c == '\r' || c == '\t') {
                        position++;
                    } else {
                        break;
                    }
                }
            }

            Object value() {
                whitespace();
                if (atEnd()) {
                    throw new ReplError("bad_json", "Unexpected end of JSON input");
                }
                char c = text.charAt(position);
                switch (c) {
                    case '{': return object();
                    case '[': return array();
                    case '"': return string();
                    case 't': literal("true"); return Boolean.TRUE;
                    case 'f': literal("false"); return Boolean.FALSE;
                    case 'n': literal("null"); return null;
                    default: return number();
                }
            }

            private void literal(String expected) {
                if (!text.startsWith(expected, position)) {
                    throw new ReplError("bad_json", "Invalid JSON literal at position " + position);
                }
                position += expected.length();
            }

            private Map<String, Object> object() {
                position++;
                Map<String, Object> result = new LinkedHashMap<String, Object>();
                whitespace();
                if (!atEnd() && text.charAt(position) == '}') {
                    position++;
                    return result;
                }
                while (true) {
                    whitespace();
                    if (atEnd() || text.charAt(position) != '"') {
                        throw new ReplError("bad_json", "Expected object key at position " + position);
                    }
                    String key = string();
                    whitespace();
                    if (atEnd() || text.charAt(position) != ':') {
                        throw new ReplError("bad_json", "Expected ':' at position " + position);
                    }
                    position++;
                    result.put(key, value());
                    whitespace();
                    if (atEnd()) {
                        throw new ReplError("bad_json", "Unterminated JSON object");
                    }
                    char separator = text.charAt(position++);
                    if (separator == '}') {
                        return result;
                    }
                    if (separator != ',') {
                        throw new ReplError("bad_json", "Expected ',' or '}' in JSON object");
                    }
                }
            }

            private List<Object> array() {
                position++;
                List<Object> result = new ArrayList<Object>();
                whitespace();
                if (!atEnd() && text.charAt(position) == ']') {
                    position++;
                    return result;
                }
                while (true) {
                    result.add(value());
                    whitespace();
                    if (atEnd()) {
                        throw new ReplError("bad_json", "Unterminated JSON array");
                    }
                    char separator = text.charAt(position++);
                    if (separator == ']') {
                        return result;
                    }
                    if (separator != ',') {
                        throw new ReplError("bad_json", "Expected ',' or ']' in JSON array");
                    }
                }
            }

            private String string() {
                position++;
                StringBuilder result = new StringBuilder();
                while (!atEnd()) {
                    char c = text.charAt(position++);
                    if (c == '"') {
                        return result.toString();
                    }
                    if (c == '\\') {
                        if (atEnd()) {
                            break;
                        }
                        char escaped = text.charAt(position++);
                        switch (escaped) {
                            case '"': result.append('"'); break;
                            case '\\': result.append('\\'); break;
                            case '/': result.append('/'); break;
                            case 'b': result.append('\b'); break;
                            case 'f': result.append('\f'); break;
                            case 'n': result.append('\n'); break;
                            case 'r': result.append('\r'); break;
                            case 't': result.append('\t'); break;
                            case 'u':
                                if (position + 4 > text.length()) {
                                    throw new ReplError("bad_json", "Invalid unicode escape");
                                }
                                result.append((char) Integer.parseInt(
                                        text.substring(position, position + 4), 16));
                                position += 4;
                                break;
                            default:
                                throw new ReplError("bad_json", "Invalid escape: \\" + escaped);
                        }
                    } else if (c < 0x20) {
                        throw new ReplError("bad_json", "Unescaped control character in string");
                    } else {
                        result.append(c);
                    }
                }
                throw new ReplError("bad_json", "Unterminated JSON string");
            }

            private Number number() {
                int start = position;
                while (!atEnd()) {
                    char c = text.charAt(position);
                    if ((c >= '0' && c <= '9') || c == '-' || c == '+' || c == '.'
                            || c == 'e' || c == 'E') {
                        position++;
                    } else {
                        break;
                    }
                }
                if (start == position) {
                    throw new ReplError("bad_json", "Invalid value at position " + start);
                }
                String token = text.substring(start, position);
                try {
                    if (token.indexOf('.') >= 0 || token.indexOf('e') >= 0
                            || token.indexOf('E') >= 0) {
                        return Double.valueOf(Double.parseDouble(token));
                    }
                    return Long.valueOf(Long.parseLong(token));
                } catch (NumberFormatException e) {
                    throw new ReplError("bad_json", "Invalid number: " + token);
                }
            }
        }
    }
}
