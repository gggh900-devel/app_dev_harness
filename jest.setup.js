/* eslint-env jest */

jest.mock('@react-native-documents/picker', () => ({
  pick: jest.fn(),
  keepLocalCopy: jest.fn(() =>
    Promise.resolve([{status: 'success', localUri: 'file:///tmp/local-copy'}]),
  ),
  types: {},
  errorCodes: {},
  isErrorWithCode: jest.fn(() => false),
}));

jest.mock('ffmpeg-kit-react-native', () => ({
  FFmpegKit: {
    execute: jest.fn(() =>
      Promise.resolve({getReturnCode: jest.fn(() => Promise.resolve(0))}),
    ),
  },
  ReturnCode: {isSuccess: jest.fn(() => true)},
}));

jest.mock('react-native-fs', () => ({
  DocumentDirectoryPath: '/tmp/documents',
}));

jest.mock('react-native-image-picker', () => ({
  launchImageLibrary: jest.fn(() => Promise.resolve({didCancel: true})),
}));

jest.mock('@react-native-picker/picker', () => {
  const React = require('react');
  const {View, Text} = require('react-native');
  const MockPicker = ({children, ...props}) =>
    React.createElement(View, props, children);
  MockPicker.Item = ({label, ...props}) =>
    React.createElement(Text, props, label ?? null);
  return {Picker: MockPicker};
});

jest.mock('react-native-sqlite-storage', () => ({
  enablePromise: jest.fn(),
  openDatabase: jest.fn(() =>
    Promise.resolve({
      executeSql: jest.fn(() =>
        Promise.resolve([{rows: {length: 0, item: () => ({})}}]),
      ),
      transaction: jest.fn(),
    }),
  ),
}));
