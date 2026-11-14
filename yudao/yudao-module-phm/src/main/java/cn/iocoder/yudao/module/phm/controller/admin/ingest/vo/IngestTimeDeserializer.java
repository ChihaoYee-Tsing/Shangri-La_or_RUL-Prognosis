package cn.iocoder.yudao.module.phm.controller.admin.ingest.vo;

import tools.jackson.core.JacksonException;
import tools.jackson.core.JsonParser;
import tools.jackson.core.JsonToken;
import tools.jackson.databind.DeserializationContext;
import tools.jackson.databind.ValueDeserializer;

import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;

/** Accept the ingest contract and existing Yudao epoch-ms clients without silently reading text as epoch 0. */
public class IngestTimeDeserializer extends ValueDeserializer<LocalDateTime> {

    @Override
    public LocalDateTime deserialize(JsonParser parser, DeserializationContext context) throws JacksonException {
        if (parser.currentToken() == JsonToken.VALUE_NUMBER_INT) {
            return LocalDateTime.ofInstant(Instant.ofEpochMilli(parser.getLongValue()), ZoneId.systemDefault());
        }
        if (parser.currentToken() == JsonToken.VALUE_STRING) {
            String value = parser.getString();
            try {
                return LocalDateTime.parse(value.replace(' ', 'T'));
            } catch (DateTimeParseException ex) {
                return (LocalDateTime) context.handleWeirdStringValue(LocalDateTime.class, value,
                        "接入时间应为 ISO 本地日期时间或 Unix 毫秒时间戳");
            }
        }
        return (LocalDateTime) context.handleUnexpectedToken(LocalDateTime.class, parser);
    }
}
